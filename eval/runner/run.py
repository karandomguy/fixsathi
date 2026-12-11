"""Feature G: eval runner. Owner: Bodke.

Plays every recording listed in eval/questions.csv to the agent over the WebSocket, as if
spoken in real time (16 kHz PCM16, 40 ms chunks), and scores:
  - top3_hit:   one of the acceptable sources ('|'-separated manual sections or ticket ids) is in the
                first 3 `source` events; blank for tool-only questions (empty expected_source)
  - right_tool: the expected tool was called (seen via source / step / test_result /
                action_proposed / escalated events)
  - first_audio_ms: from the agent's `latency` event; if none, measured here
                (end of our speech -> first agent audio frame)

    python eval/runner/run.py --url ws://localhost:8080/ws/session --limit 10   # smoke test
    python eval/runner/run.py --url wss://<backend>/ws/session                   # full run (~1 h)

Writes eval/results.csv (columns from contracts/data_formats.md), eval/results_detail.jsonl
(every event per question, to find why a question missed) and prints a summary table by
language x noise level.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fs_wav import load_16k, to_pcm16  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CHUNK_BYTES = 1280          # 40 ms at 16 kHz PCM16 (contracts/ws_events.py MIC_CHUNK_BYTES)
CHUNK_S = 0.040
NOISES = ["clean", "snr10", "snr5"]
LANG_NAMES = {"hi-IN": "Hinglish", "ta-IN": "Tanglish", "en-IN": "English"}
EVENT_TOOL = {"source": "search_knowledge", "step": "show_step", "test_result": "record_test_result",
              "escalated": "escalate_to_senior"}


@dataclass
class Outcome:
    qid: str
    language: str
    noise: str
    top3_hit: bool | None = False          # None: tool-only question, no document expected
    right_tool: bool = False
    first_audio_ms: int | None = None
    tools: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    error: str | None = None
    events: list[dict] = field(default_factory=list)


def source_matches(expected: str, section: str) -> bool:
    e, s = expected.strip().lower(), section.strip().lower()
    return bool(e) and (e == s or e in s or s in e)


def acceptable(expected_source: str) -> list[str]:
    """expected_source may list several acceptable answers, separated by '|' (as a company's
    senior engineers would grade). Empty = a tool-only question (stock check, escalation)."""
    return [x.strip() for x in (expected_source or "").split("|") if x.strip()]


def tools_from_events(events: list[dict]) -> list[str]:
    seen: list[str] = []
    for ev in events:
        t = ev.get("type")
        name = ev.get("tool") if t == "action_proposed" else EVENT_TOOL.get(t)
        if name and name not in seen:
            seen.append(name)
    return seen


def score(o: Outcome, expected_source: str, expected_tool: str, client_first_audio_ms: float | None) -> Outcome:
    sources = [e for e in o.events if e.get("type") == "source"][:3]
    o.sections = [s.get("section", "") for s in sources]
    answers = acceptable(expected_source)
    # sources are scored where searching is the right first move; a reading (record_test_result) or a
    # stock / escalation request is scored on the tool only
    scored = bool(answers) and expected_tool == "search_knowledge"
    o.top3_hit = any(source_matches(a, sec) for a in answers for sec in o.sections) if scored else None
    o.tools = tools_from_events(o.events)
    o.right_tool = expected_tool in o.tools
    lat = next((e for e in o.events if e.get("type") == "latency"), None)
    if lat is not None:
        o.first_audio_ms = int(lat.get("first_audio_ms", 0))
    elif client_first_audio_ms is not None:
        o.first_audio_ms = int(client_first_audio_ms)
    return o


async def ask(url: str, wav: Path, row: dict, noise: str, job_id: str, speed: float,
              silence_ms: int, idle_s: float, turn_timeout_s: float) -> Outcome:
    out = Outcome(qid=row["qid"], language=row["language"], noise=noise)
    pcm = to_pcm16(load_16k(wav))
    speech_end: float | None = None
    first_audio_at: float | None = None
    last_event_at = time.monotonic()
    agent_spoke = False
    done = asyncio.Event()

    async with websockets.connect(url, max_size=None, open_timeout=15) as ws:
        await ws.send(json.dumps({"type": "session_start", "job_id": job_id,
                                  "language_hint": row["language"], "resume_handle": None}))

        async def receive() -> None:
            nonlocal first_audio_at, last_event_at, agent_spoke
            async for msg in ws:
                now = time.monotonic()
                last_event_at = now
                if isinstance(msg, bytes):
                    if speech_end is not None:
                        agent_spoke = True
                        if first_audio_at is None:
                            first_audio_at = now
                    continue
                try:
                    ev = json.loads(msg)
                except ValueError:
                    continue
                out.events.append(ev)
                if speech_end is None:
                    continue
                t = ev.get("type")
                if t in {"source", "step", "test_result", "action_proposed", "escalated"} or (
                        t == "transcript" and ev.get("speaker") == "agent"):
                    agent_spoke = True
                if t == "status" and ev.get("state") in {"listening", "ended"} and agent_spoke:
                    done.set()
                if t == "status" and ev.get("state") == "ended":
                    done.set()

        rx = asyncio.create_task(receive())
        try:
            # wait for session_ready
            t0 = time.monotonic()
            while not any(e.get("type") == "session_ready" for e in out.events):
                if rx.done() or time.monotonic() - t0 > 15:
                    raise RuntimeError("no session_ready from the agent")
                await asyncio.sleep(0.02)
            # speak in real time, then a little silence so the agent's VAD ends the turn
            silence = b"\x00" * CHUNK_BYTES
            chunks = [pcm[i:i + CHUNK_BYTES].ljust(CHUNK_BYTES, b"\x00") for i in range(0, len(pcm), CHUNK_BYTES)]
            for i, c in enumerate(chunks + [silence] * max(0, silence_ms // 40)):
                await ws.send(c)
                if i == len(chunks) - 1:
                    speech_end = time.monotonic()
                await asyncio.sleep(CHUNK_S / speed)
            # wait for the agent's turn to finish
            start_wait = time.monotonic()
            while not done.is_set():
                now = time.monotonic()
                if agent_spoke and now - last_event_at > idle_s:
                    break
                if now - start_wait > turn_timeout_s or rx.done():
                    break
                await asyncio.sleep(0.05)
            try:
                await ws.send(json.dumps({"type": "control", "action": "end"}))
            except websockets.ConnectionClosed:
                pass
        except Exception as e:  # noqa: BLE001 - one bad question must not stop the run
            out.error = f"{type(e).__name__}: {e}"
        finally:
            rx.cancel()

    client_ms = (first_audio_at - speech_end) * 1000 if first_audio_at and speech_end else None
    return score(out, row.get("expected_source", ""), row.get("expected_tool", ""), client_ms)


def summarise(results: list[Outcome]) -> str:
    groups: dict[tuple[str, str], list[Outcome]] = {}
    for r in results:
        groups.setdefault((LANG_NAMES.get(r.language, r.language), r.noise), []).append(r)
        groups.setdefault(("ALL", r.noise), []).append(r)
    lines = [f"{'language':<10} {'noise':<6} {'n':>3} {'top-3 source':>13} {'right tool':>11} {'p50 ms':>7} {'p95 ms':>7} {'errors':>6}"]
    order = {"Hinglish": 0, "Tanglish": 1, "English": 2, "ALL": 9}
    for (lang, noise), rs in sorted(groups.items(), key=lambda kv: (order.get(kv[0][0], 5), kv[0][0], NOISES.index(kv[0][1]) if kv[0][1] in NOISES else 9)):
        ok = [r for r in rs if not r.error]
        pct = lambda xs: f"{100 * sum(xs) / len(xs):.0f}%" if xs else "-"  # noqa: E731
        lat = sorted(r.first_audio_ms for r in ok if r.first_audio_ms is not None)
        p50 = f"{statistics.median(lat):.0f}" if lat else "-"
        p95 = f"{lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))]:.0f}" if lat else "-"
        lines.append(f"{lang:<10} {noise:<6} {len(rs):>3} {pct([r.top3_hit for r in ok if r.top3_hit is not None]):>13} "
                     f"{pct([r.right_tool for r in ok]):>11} {p50:>7} {p95:>7} {len(rs) - len(ok):>6}")
    return "\n".join(lines)


async def run(args: argparse.Namespace) -> list[Outcome]:
    with open(args.questions, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if args.limit:
        rows = rows[: args.limit]
    noises = [n.strip() for n in args.noise.split(",") if n.strip()]
    results: list[Outcome] = []
    missing = 0
    for row in rows:
        for noise in noises:
            wav = Path(args.audio_dir) / f"{row['qid']}_{noise}.wav"
            if not wav.exists():
                missing += 1
                print(f"skip {row['qid']} {noise}: no recording at {wav}")
                continue
            o = await ask(args.url, wav, row, noise, args.job, args.speed, args.silence_ms,
                          args.idle_s, args.turn_timeout)
            mark = "ERR " + o.error if o.error else f"top3={'-' if o.top3_hit is None else 'Y' if o.top3_hit else 'n'} tool={'Y' if o.right_tool else 'n'} first_audio={o.first_audio_ms}"
            print(f"{o.qid:<5} {o.language:<6} {noise:<6} {mark}  tools={o.tools}")
            results.append(o)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "language", "noise", "top3_hit", "right_tool", "first_audio_ms"])
        for r in results:
            w.writerow([r.qid, r.language, r.noise, "" if r.top3_hit is None else int(r.top3_hit), int(r.right_tool),
                        "" if r.first_audio_ms is None else r.first_audio_ms])
    with open(Path(args.out).with_name("results_detail.jsonl"), "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps({"qid": r.qid, "language": r.language, "noise": r.noise, "error": r.error,
                                "sections": r.sections, "tools": r.tools, "events": r.events},
                               ensure_ascii=False) + "\n")
    print()
    print(summarise(results))
    if missing:
        print(f"\n{missing} recording(s) missing (skipped).")
    print(f"\nWrote {args.out}")
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="FixSathi eval runner (Feature G)")
    p.add_argument("--url", required=True, help="agent WebSocket, e.g. ws://localhost:8080/ws/session")
    p.add_argument("--limit", type=int, default=0, help="only the first N questions (smoke test)")
    p.add_argument("--questions", default=str(ROOT / "eval" / "questions.csv"))
    p.add_argument("--audio-dir", default=str(ROOT / "eval" / "questions"))
    p.add_argument("--noise", default=",".join(NOISES), help="comma list of clean,snr10,snr5")
    p.add_argument("--job", default="4821", help="job id sent in session_start")
    p.add_argument("--out", default=str(ROOT / "eval" / "results.csv"))
    p.add_argument("--speed", type=float, default=1.0, help="1.0 = real time (use 1.0 for real numbers)")
    p.add_argument("--silence-ms", type=int, default=1200, help="silence sent after speech so VAD ends the turn")
    p.add_argument("--idle-s", type=float, default=3.0, help="turn is over after this long with no events")
    p.add_argument("--turn-timeout", type=float, default=25.0)
    return p.parse_args(argv)


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
