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

const REASONS: Record<string, string> = {
  no_grounded_source: "Not in manual or tickets",
  asked_twice: "Asked twice",
  unclear_audio: "Audio unclear",
  technician_request: "Technician asked",
};

function timeAgo(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  return new Date(iso).toLocaleTimeString();
}

function App() {
  const [rows, setRows] = useState<Escalation[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [seen, setSeen] = useState<Set<string> | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API}/supervisor/escalations`);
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
      setError(`Can't reach the backend (${(e as Error).message}). Retrying…`);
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

  const open = rows.filter((r) => r.status === "new").length;

  return (
    <main>
      <header>
        <h1>FixSathi · Senior engineer</h1>
        <span className="pill">{open} waiting</span>
        <span className="mock">mock data</span>
      </header>
      {error && <p className="error">{error}</p>}
      {rows.length === 0 && !error && <p className="empty">No escalations yet. New ones appear here within 2 seconds.</p>}
      <ul>
        {rows.map((r) => (
          <li key={r.escalation_id} className={`${r.status} ${fresh.has(r.escalation_id) ? "fresh" : ""}`}>
            <div className="top">
              <strong>Job {r.job_id}</strong>
              <span>{r.technician} · {r.customer_area}</span>
              <span className="reason">{REASONS[r.reason] ?? r.reason}</span>
              <span className="time">{timeAgo(r.created_at)}</span>
            </div>
            <p className="appliance">{r.appliance}</p>
            <p className="summary">{r.summary}</p>
            <div className="bottom">
              <code>{r.escalation_id}</code>
              {r.status === "new" ? (
                <button onClick={() => accept(r.escalation_id)}>Accept</button>
              ) : (
                <span className="taken">✓ Accepted {r.accepted_at ? timeAgo(r.accepted_at) : ""}</span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
