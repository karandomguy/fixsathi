"""Feature G tests: scoring rules, noise mixing, and a full run against a tiny in-test agent."""
import asyncio
import csv
import json
import sys
from pathlib import Path

import numpy as np
import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval" / "runner"))
import fs_wav  # noqa: E402
import mix_noise  # noqa: E402
import run as runner  # noqa: E402


def test_source_matching_and_tools():
    assert runner.source_matches("Troubleshooting: outdoor fan does not run", "troubleshooting: outdoor fan does not run")
    assert runner.source_matches("T-118", "T-118")
    assert not runner.source_matches("T-118", "T-119")
    events = [{"type": "source"}, {"type": "step"}, {"type": "source"},
              {"type": "action_proposed", "tool": "create_parts_request"}]
    assert runner.tools_from_events(events) == ["search_knowledge", "show_step", "create_parts_request"]


def test_mix_at_snr_hits_the_target():
    rng = np.random.default_rng(1)
    t = np.arange(fs_wav.RATE * 2) / fs_wav.RATE
    speech = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    noise = rng.standard_normal(fs_wav.RATE * 5).astype(np.float32)
    for snr in (10, 5):
        mixed = mix_noise.mix_at_snr(speech, noise, snr)
        added = mixed - speech
        measured = 20 * np.log10(mix_noise.active_rms(speech) / np.sqrt(np.mean(added**2)))
        assert abs(measured - snr) < 0.5


def _write_questions(tmp: Path) -> Path:
    qcsv = tmp / "questions.csv"
    with open(qcsv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "language", "text", "expected_source", "expected_tool"])
        w.writerow(["q01", "hi-IN", "outdoor fan nahi chal raha", "Troubleshooting: outdoor fan does not run", "search_knowledge"])
        w.writerow(["q02", "en-IN", "outdoor fan dead", "T-999", "escalate_to_senior"])
    tone = 0.2 * np.sin(2 * np.pi * 300 * np.arange(int(fs_wav.RATE * 0.4)) / fs_wav.RATE)
    for q in ("q01", "q02"):
        fs_wav.write_wav(tmp / f"{q}_clean.wav", tone)
    return qcsv


async def _fake_agent(ws):
    frames = 0
    async for msg in ws:
        if isinstance(msg, bytes):
            assert len(msg) == runner.CHUNK_BYTES
            frames += 1
            if frames == 15:  # after the speech: answer like the agent would
                await ws.send(json.dumps({"type": "status", "state": "thinking"}))
                for sec, score in (("Troubleshooting: outdoor fan does not run", 0.84), ("T-118", 0.7)):
                    await ws.send(json.dumps({"type": "source", "turn_id": 1, "source_type": "manual",
                                              "title": "m", "section": sec, "snippet": "", "score": score}))
                await ws.send(b"\x00\x01" * 240)
                await ws.send(json.dumps({"type": "latency", "turn_id": 1, "first_audio_ms": 812,
                                          "had_tool_call": True, "tools": []}))
                await ws.send(json.dumps({"type": "status", "state": "listening"}))
            continue
        ev = json.loads(msg)
        if ev["type"] == "session_start":
            assert ev["job_id"] == "4821" and ev["language_hint"] in {"hi-IN", "en-IN"}
            await ws.send(json.dumps({"type": "session_ready", "session_id": "s", "resume_handle": "h",
                                      "resumed": False, "job": {"job_id": "4821"}}))
        if ev["type"] == "control" and ev["action"] == "end":
            await ws.close()


def test_full_run_against_a_fake_agent(tmp_path):
    qcsv = _write_questions(tmp_path)

    async def go():
        async with websockets.serve(_fake_agent, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            args = runner.parse_args(["--url", f"ws://127.0.0.1:{port}", "--questions", str(qcsv),
                                      "--audio-dir", str(tmp_path), "--noise", "clean",
                                      "--out", str(tmp_path / "results.csv"), "--speed", "20",
                                      "--idle-s", "0.5", "--turn-timeout", "5"])
            return await runner.run(args)

    results = asyncio.run(go())
    assert [(r.qid, r.top3_hit, r.right_tool, r.first_audio_ms, r.error) for r in results] == [
        ("q01", True, True, 812, None),
        ("q02", None, False, 812, None),      # escalation question: scored on the tool only
    ]
    rows = list(csv.DictReader(open(tmp_path / "results.csv")))
    assert list(rows[0]) == ["qid", "language", "noise", "top3_hit", "right_tool", "first_audio_ms"]
    assert rows[0]["top3_hit"] == "1" and rows[1]["top3_hit"] == ""
    table = runner.summarise(results)
    assert "Hinglish" in table and "English" in table and "ALL" in table


def test_several_acceptable_answers_and_tool_only_questions():
    assert runner.acceptable("T-118|Field maintenance: X") == ["T-118", "Field maintenance: X"]
    assert runner.acceptable("") == []
    o = runner.Outcome(qid="q", language="hi-IN", noise="clean")
    o.events = [{"type": "source", "section": "T-103"}]
    assert runner.score(o, "Field maintenance: X|T-103", "search_knowledge", None).top3_hit is True
    o3 = runner.Outcome(qid="q", language="hi-IN", noise="clean")
    o3.events = [{"type": "test_result"}]
    assert runner.score(o3, "Field maintenance: X", "record_test_result", None).top3_hit is None  # tool-scored
    o2 = runner.Outcome(qid="q", language="hi-IN", noise="clean")
    o2.events = [{"type": "action_proposed", "tool": "escalate_to_senior"}]
    assert runner.score(o2, "", "escalate_to_senior", None).top3_hit is None    # tool-only: not scored on source
