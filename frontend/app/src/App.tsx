import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Audio } from "./audio/audio";
import type { AgentEvent } from "./events";
import { Session, defaultWsUrl } from "./session";
import { initialState, reduce, safetyVisible, TOOL_LABELS } from "./state";
import { ScreenAwake } from "./wakelock";
import { Brand, BrandMark, Icon, humanize } from "./ui";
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
  const savedTexts = new Set(history.filter((h) => h.kind === "message").map((h) => (h as { text: string }).text));
  const liveLines = s.lines.filter((l) => !savedTexts.has(l.text)).slice(-2);
  const src = s.sources[0];
  const kind = s.step ? KIND[s.step.kind] : null;
  const a = s.action;
  const asking = a?.phase === "proposed";        // waiting for his spoken yes
  const safety = safetyVisible(s) ? s.safety : null;

  return (
    <main className="app chat">
      <header className="bar">
        <BrandMark size={26} />
        <div className="job">
          <div className="job-title">
            Job {s.job?.job_id ?? jobId}
            {s.job?.mock && <span className="tag">Mock</span>}
          </div>
          <div className="job-sub">
            <span className={`state state-${state}`} role="status">
              {state === "speaking" ? <span className="bars"><i /><i /><i /></span> : <span className="dot" />}
              {STATUS_TEXT[state] ? tr(state, lang) : state}
            </span>
            {s.job && <span className="job-unit"> · {s.job.appliance}</span>}
          </div>
        </div>
        <LangSwitch lang={lang} onChange={switchLang} />
      </header>

      {reconnecting && <div className="slim warn"><Icon name="wifiOff" size={16} />{tr("reconnectNote", lang)}</div>}
      {s.error && <div className="slim err"><Icon name="x" size={16} />{s.error.message}</div>}

      {s.step && (
        <div className={`now ${s.step.kind}`}>
          <span className="now-kind">{kind && <Icon name={kind.icon} size={14} />}{tr("now", lang)}</span>
          <p className="now-text">{s.step.text}</p>
          {src && <p className="now-src"><Icon name="doc" size={12} />{src.title} · {src.section}{s.sources.length > 1 ? ` · +${s.sources.length - 1}` : ""}</p>}
        </div>
      )}
      {safety && (
        <div className="slim safety-strip">
          <Icon name="shield" size={16} />
          <span><b>{tr("safety", lang)}{safety.refrigerant ? ` · ${safety.refrigerant}` : ""}:</b> {safety.steps.join(" · ")}</span>
        </div>
      )}

      <section className="thread" aria-live="polite" ref={historyEnd}>
        {history.length === 0 && liveLines.length === 0 && (
          <div className="thread-empty">
            <p className="thread-empty-title">{tr("idleStep", lang)}</p>
            <p className="muted small">{tr("idleHint", lang)}</p>
          </div>
        )}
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
      </section>

      {asking && a && (
        <div className="ask">
          <span className="ask-label"><span className="dot" />{TOOL_LABELS[a.tool] ?? humanize(a.tool)} · {tr("needsOk", lang)}</span>
          {a.readback && <p className="ask-text">“{a.readback}”</p>}
          <p className="ask-hint">{tr("confirm", lang)}</p>
        </div>
      )}

      <footer className="dock slim-dock">
        <span className="metrics">
          <Icon name="clock" size={14} />
          {s.latency ? <><b>{(s.latency.first_audio_ms / 1000).toFixed(1)} s</b> {tr("reply", lang)}{s.latency.p50_ms != null && <> · p50 {(s.latency.p50_ms / 1000).toFixed(1)} · p95 {((s.latency.p95_ms ?? 0) / 1000).toFixed(1)}</>}</> : "—"}
        </span>
        <span className="dock-btns">
          <button className="icon-btn" onClick={togglePause} disabled={ended} aria-label={paused ? tr("resume", lang) : tr("pause", lang)}>
            <Icon name={paused ? "play" : "pause"} size={20} />
          </button>
          <button className="icon-btn danger" onClick={end} disabled={ended} aria-label={tr("end", lang)}>
            <Icon name="stop" size={18} />
          </button>
        </span>
      </footer>
    </main>
  );
}
