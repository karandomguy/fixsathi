import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Escalation = {
  escalation_id: string;
  job_id: string;
  technician: string;
  reason: string;
  summary: string;
  status: "new" | "accepted";
  created_at: string;
  accepted_at: string | null;
  appliance: string;
  customer_area: string;
  mock: boolean;
};

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";
const POLL_MS = 2000;
// "/console/?job=4821-ab12": only that job (the split-screen demo shows one visitor's job)
const JOB = new URLSearchParams(location.search).get("job");

const REASONS: Record<string, string> = {
  no_grounded_source: "Not in manual or tickets",
  asked_twice: "Asked twice",
  unclear_audio: "Audio unclear",
  technician_request: "Technician asked",
};

function duration(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
  return `${Math.floor(s / 86400)}d`;
}

function timeAgo(iso: string, suffix = true): string {
  const d = duration(Date.now() - new Date(iso).getTime());
  return suffix ? `${d} ago` : d;
}

function App() {
  const [rows, setRows] = useState<Escalation[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [seen, setSeen] = useState<Set<string> | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const [tab, setTab] = useState<"waiting" | "accepted" | "all">(JOB ? "all" : "waiting");
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 15000); return () => clearInterval(t); }, []);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API}/supervisor/escalations${JOB ? `?job_id=${encodeURIComponent(JOB)}` : ""}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: Escalation[] = await res.json();
      setRows(data);
      setError(null);
      setSeen((prev) => {
        const ids = new Set(data.map((r) => r.escalation_id));
        if (prev) {
          const added = data.filter((r) => !prev.has(r.escalation_id)).map((r) => r.escalation_id);
          if (added.length) {
            setFresh(new Set(added));
            setTimeout(() => setFresh(new Set()), 4000);
          }
        }
        return ids;
      });
    } catch (e) {
      setError(`Can't reach the backend (${(e as Error).message}). Retrying every 2 s.`);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  const accept = async (id: string) => {
    await fetch(`${API}/supervisor/escalations/${encodeURIComponent(id)}/accept`, { method: "POST" });
    load();
  };

  const waiting = rows.filter((r) => r.status === "new");
  const accepted = rows.filter((r) => r.status === "accepted");
  const shown = tab === "waiting" ? waiting : tab === "accepted" ? accepted : rows;
  const oldest = waiting.reduce<string | null>((o, r) => (!o || r.created_at < o ? r.created_at : o), null);
  const medianPickup = (() => {
    const xs = accepted.filter((r) => r.accepted_at).map((r) => new Date(r.accepted_at!).getTime() - new Date(r.created_at).getTime()).sort((x, y) => x - y);
    return xs.length ? duration(xs[Math.floor(xs.length / 2)]) : "—";
  })();

  return (
    <div className="shell">
      <nav className="topnav">
        <div className="nav-inner">
          <span className="brand"><BrandMark /><span className="brand-name">FixSathi</span></span>
          <span className="nav-sep" />
          <span className="nav-item active">Escalations</span>
          <span className="nav-spacer" />
          <span className={`live ${error ? "down" : ""}`}><span className="live-dot" />{error ? "Offline" : "Live"}</span>
          <span className="tag">Mock data</span>
        </div>
      </nav>

      <main>
        <div className="page-head">
          <div>
            <h1>Escalations</h1>
            <p className="sub">{JOB
              ? <>Showing job <b>{JOB}</b> only. When the technician asks for a senior, the case lands here within 2 seconds.</>
              : "Field jobs where the assistant had no grounded answer and the technician agreed to bring in a senior engineer."}</p>
          </div>
        </div>

        <section className="stats">
          <div className="stat"><span className="stat-label">Waiting</span><span className={`stat-value ${waiting.length ? "attn" : ""}`}>{waiting.length}</span></div>
          <div className="stat"><span className="stat-label">Oldest waiting</span><span className="stat-value">{oldest ? timeAgo(oldest, false) : "—"}</span></div>
          <div className="stat"><span className="stat-label">Accepted</span><span className="stat-value">{accepted.length}</span></div>
          <div className="stat"><span className="stat-label">Median pickup</span><span className="stat-value">{medianPickup}</span></div>
        </section>

        {error && <div className="alert">{error}</div>}

        <div className="panel">
          <div className="panel-head">
            <div className="tabs" role="tablist">
              {(["waiting", "accepted", "all"] as const).map((k) => (
                <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
                  {k === "waiting" ? "Waiting" : k === "accepted" ? "Accepted" : "All"}
                  <span className="count">{k === "waiting" ? waiting.length : k === "accepted" ? accepted.length : rows.length}</span>
                </button>
              ))}
            </div>
            <span className="panel-note">Refreshes every 2 s</span>
          </div>

          {shown.length === 0 ? (
            <div className="empty">
              <p className="empty-title">{tab === "waiting" ? "No one is waiting" : "Nothing here yet"}</p>
              <p>New escalations from the field appear here within 2 seconds.</p>
            </div>
          ) : (
            <ul className="rows">
              {shown.map((r) => (
                <li key={r.escalation_id} className={`row ${r.status} ${fresh.has(r.escalation_id) ? "fresh" : ""}`}>
                  <div className="row-main">
                    <div className="row-top">
                      <span className="job">Job {r.job_id}</span>
                      <span className={`reason r-${r.reason}`}>{REASONS[r.reason] ?? r.reason}</span>
                      <code>{r.escalation_id}</code>
                    </div>
                    <p className="summary">{r.summary}</p>
                    <div className="meta">
                      <span>{r.technician}</span><span className="dot-sep" />
                      <span>{r.customer_area}</span><span className="dot-sep" />
                      <span>{r.appliance}</span>
                    </div>
                  </div>
                  <div className="row-side">
                    <span className="time" title={new Date(r.created_at).toLocaleString()}>{timeAgo(r.created_at)}</span>
                    {r.status === "new" ? (
                      <button className="btn" onClick={() => accept(r.escalation_id)}>Accept &amp; call {r.technician}</button>
                    ) : (
                      <span className="accepted-label">Accepted · calling {r.technician}{r.accepted_at ? ` · ${timeAgo(r.accepted_at)}` : ""}</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </main>
    </div>
  );
}

function BrandMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#0f766e" />
      <g fill="#ffffff" transform="translate(16 16)">
        {[0, 120, 240].map((r) => (
          <path key={r} transform={`rotate(${r})`} d="M0 -1.6 C 2.6 -3.2 3.6 -7.6 1.2 -10.4 C -1.4 -9.6 -2.4 -5.4 -1.4 -1.4 Z" />
        ))}
        <circle r="2.1" />
      </g>
    </svg>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
