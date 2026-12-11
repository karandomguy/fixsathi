import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Audio } from "./audio/audio";
import type { AgentEvent } from "./events";
import { Session, defaultWsUrl } from "./session";
import { initialState, reduce, safetyVisible, TOOL_LABELS } from "./state";
import { ScreenAwake } from "./wakelock";
import { Brand, BrandMark, Icon, humanize, unit } from "./ui";

// Small debug hook so a done-check can read numbers from the page (e.g. flush time).
const debug = ((window as any).__fixsathi = { framesSent: 0, flushes: [] as { ms: number; dropped: number }[] });

function jobFromPath(): string | null {
  const m = location.pathname.match(/^\/j\/([^/]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

const STATUS_TEXT: Record<string, string> = {
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  reconnecting: "Reconnecting",
  paused: "Paused",
  ended: "Session ended",
};

const KIND: Record<string, { label: string; icon: string }> = {
  check: { label: "Visual check", icon: "eye" },
  electrical: { label: "Electrical test", icon: "bolt" },
  refrigerant: { label: "Refrigerant work", icon: "flame" },
};

const RESULT_LABELS: Record<string, string> = {
  request_id: "Request", job_id: "Job", escalation_id: "Escalation", status: "Status",
  source_location: "From", updated_fields: "Updated",
};

/** Where the reading sits against the rated value, with the ±10% pass band. */
function Gauge({ value, rated }: { value: number; rated: number }) {
  const max = rated * 1.6 || 1;
  const pct = (v: number) => `${Math.min(100, Math.max(0, (v / max) * 100))}%`;
  return (
    <div className="gauge" aria-hidden="true">
      <div className="gauge-band" style={{ left: pct(rated * 0.9), width: `calc(${pct(rated * 1.1)} - ${pct(rated * 0.9)})` }} />
      <div className="gauge-rated" style={{ left: pct(rated) }} />
      <div className="gauge-value" style={{ left: pct(value) }} />
    </div>
  );
}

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
      <main className="intro">
        <Brand />
        <div className="intro-body">
          <h1>Open your job link</h1>
          <p className="muted">Your job message has a link like <code>/j/4821</code>. Open it on this phone to start.</p>
        </div>
      </main>
    );
  }

  if (!started) {
    return (
      <main className="intro">
        <Brand />
        <div className="intro-body">
          <p className="eyebrow">Job {jobId}</p>
          <h1>Hands-free repair assistant</h1>
          <p className="muted">Describe the fault in Hindi, Tamil or English. FixSathi checks the manual and past repairs, and walks you through the tests.</p>
          <button className="start" onClick={start} aria-label="Start job">
            <span className="start-ring" />
            <Icon name="mic" size={34} />
          </button>
          <p className="start-label">Start job</p>
          <p className="muted small">Tap once to allow the mic. After that, just talk.</p>
          {startError && <p className="notice err"><Icon name="x" size={16} />{startError}</p>}
        </div>
        <p className="intro-foot muted small">Works with Bluetooth earphones · Screen stays on during the job</p>
      </main>
    );
  }

  const reconnecting = s.connection === "reconnecting" || s.connection === "connecting";
  const ended = s.connection === "ended";
  const state = reconnecting ? "reconnecting" : paused ? "paused" : ended ? "ended" : s.status ?? "listening";
  const lastLines = s.lines.slice(-3);
  const src = s.sources[0];
  const kind = s.step ? KIND[s.step.kind] : null;
  const t = s.testResult;
  const a = s.action;
  const actionFirst = a?.phase === "proposed"; // waiting for a spoken yes: show it right under the step

  const actionCard = a && (
    <section className={`card action ${a.phase}`}>
      <div className="card-head">
        <span className="label">{TOOL_LABELS[a.tool] ?? humanize(a.tool)}</span>
        <span className={`chip ${a.phase}`}>
          {a.phase === "proposed" ? <><span className="dot" />Needs your OK</> : a.phase === "done" ? <><Icon name="check" size={14} />Done</> : <><Icon name="x" size={14} />Cancelled</>}
        </span>
      </div>
      {a.readback && <p className="readback">“{a.readback}”</p>}
      {a.phase === "proposed" && <p className="hint">Say <b>“haan”</b> to confirm or <b>“nahi”</b> to cancel.</p>}
      {a.phase !== "proposed" && a.result && (
        <dl className="kv">
          {Object.entries(a.result).filter(([k]) => k !== "mock").map(([k, v]) => (
            <div key={k}><dt>{RESULT_LABELS[k] ?? humanize(k)}</dt><dd>{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>
          ))}
          {a.result.mock ? <div><dt>Data</dt><dd><span className="tag">Mock</span></dd></div> : null}
        </dl>
      )}
    </section>
  );

  return (
    <main className="app">
      <header className="bar">
        <BrandMark size={26} />
        <div className="job">
          <div className="job-title">
            Job {s.job?.job_id ?? jobId}
            {s.job?.mock && <span className="tag">Mock</span>}
          </div>
          {s.job && <div className="job-sub">{s.job.appliance} · {s.job.refrigerant}{s.job.customer_area ? ` · ${s.job.customer_area}` : ""}</div>}
        </div>
        <span className={`state state-${state}`} role="status">
          {state === "speaking" ? <span className="bars"><i /><i /><i /></span> : <span className="dot" />}
          {STATUS_TEXT[state]}
        </span>
      </header>

      {reconnecting && (
        <div className="notice warn"><Icon name="wifiOff" size={18} />Network dropped. Reconnecting — your job is kept.</div>
      )}
      {s.error && <div className="notice err"><Icon name="x" size={18} />{s.error.message}</div>}

      <div className="stack">
        {safetyVisible(s) && s.safety && (
          <section className="safety">
            <div className="safety-head">
              <Icon name="shield" size={20} />
              <span>Safety first</span>
              {s.safety.refrigerant && <span className="safety-ref">{s.safety.refrigerant}</span>}
            </div>
            <ol>{s.safety.steps.map((x) => <li key={x}>{x}</li>)}</ol>
          </section>
        )}

        <section className={`step ${s.step?.kind ?? "idle"}`}>
          <div className="step-kind">
            {kind ? <><Icon name={kind.icon} size={16} />{kind.label}</> : <><Icon name="mic" size={16} />Waiting for you</>}
          </div>
          <p className="step-text">{s.step?.text ?? "Bolo, kya problem hai?"}</p>
          {!s.step && <p className="muted">Describe the fault, for example “outdoor fan nahi chal raha”.</p>}
        </section>

        {actionFirst && actionCard}
        {t && (
          <section className={`card reading ${t.verdict}`}>
            <div className="card-head">
              <span className="label">{humanize(t.test)}</span>
              <span className={`verdict ${t.verdict}`}><Icon name={t.verdict === "PASS" ? "check" : "x"} size={14} />{t.verdict}</span>
            </div>
            <div className="reading-row">
              <span className="reading-value">{t.value}<small>{unit(t.unit)}</small></span>
              <span className="muted">rated {t.rated_value} {unit(t.unit)}</span>
            </div>
            <Gauge value={t.value} rated={t.rated_value} />
            <div className="card-foot muted small">Pass band ±10% of rated{t.mock && <span className="tag">Mock</span>}</div>
          </section>
        )}

        {!actionFirst && actionCard}

        {s.escalated && (
          <section className="card escalated">
            <div className="card-head">
              <span className="label"><Icon name="user" size={16} />Senior engineer notified</span>
              <code>{s.escalated.escalation_id}</code>
            </div>
            <p className="small">{s.escalated.summary}</p>
          </section>
        )}

        {src && (
          <p className="source">
            <Icon name="doc" size={15} />
            <span><b>{src.title}</b> · {src.section}</span>
            {s.sources.length > 1 && <span className="more">+{s.sources.length - 1}</span>}
          </p>
        )}

        <section className="transcript" aria-live="polite">
          {lastLines.map((l) => (
            <p key={l.key + l.text.length} className={`line ${l.speaker} ${l.final ? "" : "partial"}`}>
              <span className="who">{l.speaker === "agent" ? "FixSathi" : "You"}</span>
              <span>{l.text}</span>
            </p>
          ))}
        </section>
      </div>

      <footer className="dock">
        <div className="metrics">
          <span><Icon name="clock" size={14} />{s.latency ? <><b>{s.latency.first_audio_ms}</b> ms reply</> : "—"}</span>
          {s.latency?.p50_ms != null && <span>p50 {s.latency.p50_ms} · p95 {s.latency.p95_ms}</span>}
          {awake && <span>Screen on</span>}
        </div>
        <div className="controls">
          <button className="btn secondary" onClick={togglePause} disabled={ended}>
            <Icon name={paused ? "play" : "pause"} size={20} />{paused ? "Resume" : "Pause"}
          </button>
          <button className="btn danger" onClick={end} disabled={ended}>
            <Icon name="stop" size={18} />End
          </button>
        </div>
      </footer>
    </main>
  );
}
