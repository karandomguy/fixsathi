import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Audio } from "./audio/audio";
import type { AgentEvent } from "./events";
import { Session, defaultWsUrl } from "./session";
import { initialState, reduce, safetyVisible, TOOL_LABELS } from "./state";
import { ScreenAwake } from "./wakelock";
import { Brand, BrandMark, Icon, humanize, unit } from "./ui";
import { eventLine, fetchTimeline, t as tr, type Lang, type TimelineItem } from "./history";

const HISTORY_POLL_MS = 2500;

function initialLang(param: string | null): Lang {
  if (param === "hi-IN" || param === "en-IN") return param;
  try {
    const saved = localStorage.getItem("fixsathi.lang");
    if (saved === "hi-IN" || saved === "en-IN") return saved;
  } catch { /* private mode: fine */ }
  return "hi-IN";
}

/** Hindi | English. Hindi is written the way technicians type it, in Roman letters. */
function LangSwitch({ lang, onChange }: { lang: Lang; onChange: (l: Lang) => void }) {
  return (
    <div className="lang" role="group" aria-label="Language">
      <button aria-pressed={lang === "hi-IN"} className={lang === "hi-IN" ? "on" : ""} onClick={() => onChange("hi-IN")}>Hindi</button>
      <button aria-pressed={lang === "en-IN"} className={lang === "en-IN" ? "on" : ""} onClick={() => onChange("en-IN")}>English</button>
    </div>
  );
}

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
  const [lang, setLang] = useState<Lang>(() => initialLang(params.get("lang")));
  const [history, setHistory] = useState<TimelineItem[]>([]);
  const historyEnd = useRef<HTMLDivElement | null>(null);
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

  const switchLang = (l: Lang) => {
    setLang(l);
    try { localStorage.setItem("fixsathi.lang", l); } catch { /* fine */ }
    session.current?.setLanguage(l);
  };

  // The job's saved history: survives reconnects, and shows what the senior engineer did.
  useEffect(() => {
    if (!started || !jobId) return;
    let live = true;
    const load = () => fetchTimeline(jobId).then((h) => live && setHistory(h)).catch(() => { /* keep the last one */ });
    load();
    const timer = setInterval(load, HISTORY_POLL_MS);
    return () => { live = false; clearInterval(timer); };
  }, [started, jobId]);

  useEffect(() => {   // keep the newest line in view inside the history box (not the whole page)
    const box = historyEnd.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [history.length, s.lines.length]);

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
        <div className="intro-top"><Brand /><LangSwitch lang={lang} onChange={switchLang} /></div>
        <div className="intro-body">
          <p className="eyebrow">Job {jobId}</p>
          <h1>{tr("introTitle", lang)}</h1>
          <p className="muted">{tr("introText", lang)}</p>
          <button className="start" onClick={start} aria-label="Start job">
            <span className="start-ring" />
            <Icon name="mic" size={34} />
          </button>
          <p className="start-label">{tr("startJob", lang)}</p>
          <p className="muted small">{tr("tapOnce", lang)}</p>
          {startError && <p className="notice err"><Icon name="x" size={16} />{startError}</p>}
        </div>
        <p className="intro-foot muted small">{tr("introFoot", lang)}</p>
      </main>
    );
  }

  const reconnecting = s.connection === "reconnecting" || s.connection === "connecting";
  const ended = s.connection === "ended";
  const state = reconnecting ? "reconnecting" : paused ? "paused" : ended ? "ended" : s.status ?? "listening";
  // saved history, then any live line not saved yet (the words being spoken right now)
  const savedTexts = new Set(history.filter((h) => h.kind === "message").slice(-6).map((h) => (h as { text: string }).text));
  const liveLines = s.lines.filter((l) => !savedTexts.has(l.text)).slice(-2);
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
          {a.phase === "proposed" ? <><span className="dot" />{tr("needsOk", lang)}</> : a.phase === "done" ? <><Icon name="check" size={14} />Done</> : <><Icon name="x" size={14} />Cancelled</>}
        </span>
      </div>
      {a.readback && <p className="readback">“{a.readback}”</p>}
      {a.phase === "proposed" && <p className="hint">{tr("confirm", lang)}</p>}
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
        <LangSwitch lang={lang} onChange={switchLang} />
      </header>
      <div className="statusline">
        <span className={`state state-${state}`} role="status">
          {state === "speaking" ? <span className="bars"><i /><i /><i /></span> : <span className="dot" />}
          {STATUS_TEXT[state] ? tr(state, lang) : state}
        </span>
      </div>

      {reconnecting && (
        <div className="notice warn"><Icon name="wifiOff" size={18} />{tr("reconnectNote", lang)}</div>
      )}
      {s.error && <div className="notice err"><Icon name="x" size={18} />{s.error.message}</div>}

      <div className="stack">
        {safetyVisible(s) && s.safety && (
          <section className="safety">
            <div className="safety-head">
              <Icon name="shield" size={20} />
              <span>{tr("safety", lang)}</span>
              {s.safety.refrigerant && <span className="safety-ref">{s.safety.refrigerant}</span>}
            </div>
            <ol>{s.safety.steps.map((x) => <li key={x}>{x}</li>)}</ol>
          </section>
        )}

        <section className={`step ${s.step?.kind ?? "idle"}`}>
          <div className="step-kind">
            {kind ? <><Icon name={kind.icon} size={16} />{kind.label}</> : <><Icon name="mic" size={16} />{tr("waiting", lang)}</>}
          </div>
          <p className="step-text">{s.step?.text ?? tr("idleStep", lang)}</p>
          {!s.step && <p className="muted">{tr("idleHint", lang)}</p>}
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

        <section className="history" aria-live="polite">
          <div className="history-head"><span>{tr("history", lang)}</span><span>{tr("saved", lang)}</span></div>
          <div className="history-list" ref={historyEnd}>
            {history.length === 0 && liveLines.length === 0 && <p className="muted small">{tr("empty", lang)}</p>}
            {history.map((h, i) => {
              if (h.kind === "message") {
                return <p key={i} className={`msg ${h.speaker}`}>{h.speaker === "agent" && <b>FixSathi</b>}{h.text}</p>;
              }
              const ev = eventLine(h, lang);
              return ev && <p key={i} className={`ev ${ev.tone}`}><span className="dot" />{ev.text}</p>;
            })}
            {liveLines.map((l) => (
              <p key={l.key + l.text.length} className={`msg ${l.speaker} ${l.final ? "" : "partial"}`}>{l.speaker === "agent" && <b>FixSathi</b>}{l.text}</p>
            ))}
          </div>
        </section>
      </div>

      <footer className="dock">
        <div className="metrics">
          <span><Icon name="clock" size={14} />{s.latency ? <><b>{s.latency.first_audio_ms}</b> ms {tr("reply", lang)}</> : "—"}</span>
          {s.latency?.p50_ms != null && <span>p50 {s.latency.p50_ms} · p95 {s.latency.p95_ms}</span>}
          {awake && <span>Screen on</span>}
        </div>
        <div className="controls">
          <button className="btn secondary" onClick={togglePause} disabled={ended}>
            <Icon name={paused ? "play" : "pause"} size={20} />{paused ? tr("resume", lang) : tr("pause", lang)}
          </button>
          <button className="btn danger" onClick={end} disabled={ended}>
            <Icon name="stop" size={18} />{tr("end", lang)}
          </button>
        </div>
      </footer>
    </main>
  );
}
