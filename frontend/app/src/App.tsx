import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Audio } from "./audio/audio";
import type { AgentEvent } from "./events";
import { Session, defaultWsUrl } from "./session";
import { initialState, reduce, safetyVisible, TOOL_LABELS } from "./state";
import { ScreenAwake } from "./wakelock";

// Small debug hook so a done-check can read numbers from the page (e.g. flush time).
const debug = ((window as any).__fixsathi = { framesSent: 0, flushes: [] as { ms: number; dropped: number }[] });

function jobFromPath(): string | null {
  const m = location.pathname.match(/^\/j\/([^/]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

const STATUS_TEXT: Record<string, string> = {
  listening: "Listening…",
  thinking: "Thinking…",
  speaking: "Speaking",
  reconnecting: "Reconnecting…",
  paused: "Paused",
  ended: "Job session ended",
};

export default function App() {
  const jobId = jobFromPath();
  const params = new URLSearchParams(location.search);
  const lang = params.get("lang");
  const noMic = params.get("nomic") === "1"; // test mode: no mic, playback and events only
  const [s, dispatch] = useReducer(reduce, initialState);
  const [started, setStarted] = useState(false);
  const [paused, setPaused] = useState(false);
  const [awake, setAwake] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const audio = useRef<Audio | null>(null);
  const session = useRef<Session | null>(null);
  const wake = useRef<ScreenAwake | null>(null);
  const pausedRef = useRef(false);

  const onEvent = useCallback((e: AgentEvent) => {
    if (e.type === "interrupted") {
      const t0 = performance.now();
      const dropped = audio.current?.flush() ?? 0;
      debug.flushes.push({ ms: +(performance.now() - t0).toFixed(2), dropped });
    }
    dispatch({ kind: "event", event: e });
  }, []);

  const start = async () => {
    if (!jobId) return;
    setStartError(null);
    try {
      const a = new Audio();
      await a.start((frame) => {
        if (!pausedRef.current) {
          session.current?.sendAudio(frame);
          debug.framesSent++;
        }
      }, { mic: !noMic });
      audio.current = a;
    } catch (err) {
      setStartError(
        location.protocol !== "https:" && location.hostname !== "localhost"
          ? "Mic needs https:// or localhost. Use USB port forwarding or HTTPS=1 (see README)."
          : `Mic not available: ${(err as Error).message}`,
      );
      return;
    }
    wake.current = new ScreenAwake(setAwake);
    await wake.current.on();
    const sess = new Session(defaultWsUrl(), jobId, lang, {
      onEvent,
      onAudio: (chunk) => audio.current?.play(chunk),
      onConnection: (c) => dispatch({ kind: "connection", connection: c }),
    });
    session.current = sess;
    sess.connect();
    setStarted(true);
  };

  const togglePause = () => {
    const next = !paused;
    setPaused(next);
    pausedRef.current = next;
    audio.current?.setMicEnabled(!next);
    if (next) audio.current?.flush();
    session.current?.control(next ? "pause" : "resume");
  };

  const end = async () => {
    session.current?.control("end");
    await audio.current?.stop();
    await wake.current?.off();
    dispatch({ kind: "connection", connection: "ended" });
  };

  useEffect(() => {
    const online = () => session.current?.nudge();
    window.addEventListener("online", online);
    return () => {
      window.removeEventListener("online", online);
      session.current?.close();
    };
  }, []);

  if (!jobId) {
    return (
      <main className="center">
        <h1>FixSathi</h1>
        <p>Open the job link from your job message, for example <code>/j/4821</code>.</p>
      </main>
    );
  }

  if (!started) {
    return (
      <main className="center">
        <h1>FixSathi</h1>
        <p className="muted">Job {jobId}</p>
        <button className="start" onClick={start}>🎙️ Start job</button>
        <p className="muted small">One tap to allow the mic. Then just talk, hands free.</p>
        {startError && <p className="err">{startError}</p>}
      </main>
    );
  }

  const reconnecting = s.connection === "reconnecting" || s.connection === "connecting";
  const statusText = reconnecting ? "Reconnecting…" : paused ? "Paused" : STATUS_TEXT[s.status ?? "listening"];
  const lastLines = s.lines.slice(-3);
  const src = s.sources[0];

  return (
    <main className="app">
      <header>
        <div>
          <strong>Job {s.job?.job_id ?? jobId}</strong>
          {s.job && <span className="muted"> · {s.job.appliance} · {s.job.refrigerant}</span>}
          {s.job?.mock && <span className="mock">mock</span>}
        </div>
        <span className={`status ${reconnecting ? "warn" : s.status ?? ""}`}>{statusText}</span>
      </header>

      {reconnecting && <div className="banner">Network dropped. Reconnecting… your job is kept.</div>}
      {s.error && <div className="banner err">{s.error.message}</div>}

      {safetyVisible(s) && s.safety && (
        <section className="safety">
          <h2>⚠️ Safety first{s.safety.refrigerant ? ` · ${s.safety.refrigerant}` : ""}</h2>
          <ul>{s.safety.steps.map((x) => <li key={x}>{x}</li>)}</ul>
        </section>
      )}

      <section className={`step ${s.step?.kind ?? ""}`}>
        <span className="kind">{s.step ? s.step.kind : "waiting"}</span>
        <p>{s.step?.text ?? "Bolo, kya problem hai? (Describe the fault)"}</p>
      </section>

      {s.testResult && (
        <section className={`card test ${s.testResult.verdict}`}>
          <span>{s.testResult.test.replace(/_/g, " ")}</span>
          <strong>{s.testResult.value} {s.testResult.unit}</strong>
          <span className="muted">rated {s.testResult.rated_value} {s.testResult.unit}</span>
          <b>{s.testResult.verdict}</b>
          {s.testResult.mock && <span className="mock">mock</span>}
        </section>
      )}

      {s.action && (
        <section className={`card action ${s.action.phase}`}>
          <div className="row">
            <strong>{TOOL_LABELS[s.action.tool] ?? s.action.tool}</strong>
            <span className="phase">
              {s.action.phase === "proposed" ? "Waiting for your “haan”" : s.action.phase === "done" ? "✓ Done" : "✕ Cancelled"}
            </span>
          </div>
          {s.action.readback && <p className="readback">“{s.action.readback}”</p>}
          {s.action.phase !== "proposed" && s.action.result && (
            <p className="muted small">
              {Object.entries(s.action.result).filter(([k]) => k !== "mock").map(([k, v]) => `${k}: ${v}`).join(" · ")}
              {s.action.result.mock ? <span className="mock">mock</span> : null}
            </p>
          )}
        </section>
      )}

      {s.escalated && (
        <section className="card escalated">
          <strong>Sent to senior engineer</strong> <code>{s.escalated.escalation_id}</code>
          <p className="small">{s.escalated.summary}</p>
        </section>
      )}

      {src && (
        <p className="source">📄 {src.title} · {src.section}{s.sources.length > 1 ? ` (+${s.sources.length - 1})` : ""}</p>
      )}

      <section className="transcript">
        {lastLines.map((l) => (
          <p key={l.key + l.text.length} className={`${l.speaker} ${l.final ? "" : "partial"}`}>
            <b>{l.speaker === "agent" ? "FixSathi" : "You"}:</b> {l.text}
          </p>
        ))}
      </section>

      <footer>
        <div className="latency">
          ⏱ {s.latency ? `${s.latency.first_audio_ms} ms` : "–"}
          {s.latency?.p50_ms != null && <> · p50 {s.latency.p50_ms} · p95 {s.latency.p95_ms}</>}
          <span className="muted small"> {awake ? "· screen on" : ""}</span>
        </div>
        <div className="buttons">
          <button className="pause" onClick={togglePause} disabled={s.connection === "ended"}>{paused ? "▶ Resume" : "⏸ Pause"}</button>
          <button className="end" onClick={end} disabled={s.connection === "ended"}>End</button>
        </div>
      </footer>
    </main>
  );
}
