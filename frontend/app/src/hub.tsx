// The one submitted link. "/" is the hub; "/demo/<job>" puts both people of one job side by side.
import { useState } from "react";
import { BrandMark, Icon } from "./ui";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

const TRY = [
  { say: "“1.5 ton AC, outdoor fan nahi chal raha, compressor chal raha hai”", what: "It cites the manual and asks for a capacitor test first." },
  { say: "“Capacitor ka reading 0.3 aa raha hai”, then “haan”", what: "FAIL against 2.5 rated. It reads the order back and waits for your yes." },
  { say: "“Compressor do minute mein trip ho jaata hai, senior ko bhejo”", what: "No grounded answer, so it escalates. Watch it reach the senior’s page." },
];

async function newDemoJob(): Promise<string> {
  const res = await fetch(`${API}/demo/jobs`, { method: "POST" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()).job_id;
}

function Mark() {
  return (
    <span className="hub-brand">
      <BrandMark size={30} />
      <span className="hub-name">FixSathi</span>
    </span>
  );
}

export function Hub() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const go = async (where: "demo" | "tech") => {
    setBusy(where);
    setError(null);
    try {
      const job = await newDemoJob();
      location.href = where === "demo" ? `/demo/${encodeURIComponent(job)}` : `/j/${encodeURIComponent(job)}`;
    } catch (e) {
      setError(`Could not start a demo job (${(e as Error).message}). Please try again.`);
      setBusy(null);
    }
  };

  return (
    <div className="hub">
      <header className="hub-top">
        <Mark />
        <span className="hub-sub">Prototype · Build with Google Gemini</span>
        <span className="hub-mock">Demo · mock data</span>
      </header>

      <section className="hub-hero">
        <div className="hub-copy">
          <p className="eyebrow">Voice copilot for AC service technicians</p>
          <h1>Talk to the manual.<br />Fix it on the first visit.</h1>
          <p className="hub-lead">The technician speaks Hindi or English at the outdoor unit. FixSathi finds the answer in the service
            manual and past tickets, walks through one test at a time, and asks before it orders a part.</p>
          <div className="hub-cta wide-only">
            <button className="hub-start" onClick={() => go("demo")} disabled={!!busy}>
              <Icon name="mic" size={20} />{busy === "demo" ? "Starting…" : "Start the live demo"}
            </button>
            <span className="muted">Both screens side by side<br />Allow the mic · about 2 minutes</span>
          </div>
          <p className="hub-q narrow-only">Who are you in this demo?</p>
        </div>

        <div className="wide-only hub-try-side"><div className="hub-try">
          <p className="hub-label">What to try · say these out loud</p>
          {TRY.map((t, i) => (
            <div key={i} className="hub-try-row">
              <span className={`num ${i === 2 ? "amber" : ""}`}>{i + 1}</span>
              <div><p className="say">{t.say}</p><p className="what">{t.what}</p></div>
            </div>
          ))}
        </div></div>
      </section>

      {error && <p className="notice err"><Icon name="x" size={16} />{error}</p>}

      <section className="hub-roles">
        <button className="role tech" onClick={() => go("tech")} disabled={!!busy}>
          <Icon name="mic" size={24} />
          <span className="role-title">{busy === "tech" ? "Starting…" : "I’m the technician"}</span>
          <span className="role-text">Speak the fault, follow the tests, and confirm the part order by voice.</span>
          <span className="role-go">Open technician app →</span>
        </button>
        <a className="role senior" href="/console/">
          <Icon name="user" size={24} />
          <span className="role-title">I’m the senior engineer</span>
          <span className="role-text">See escalations arrive live, with the job summary, tests done and transcript.</span>
          <span className="role-go">Open supervisor page →</span>
        </a>
        <div className="role note wide-only">
          <Icon name="doc" size={24} />
          <span className="role-title">Try it on your phone</span>
          <span className="role-text">Open this same link on a phone to talk hands-free with earphones, while this screen shows the senior’s page.</span>
        </div>
      </section>

      <div className="narrow-only hub-try-wrap"><div className="hub-try">
          <p className="hub-label">What to try · say these out loud</p>
          {TRY.map((t, i) => (
            <div key={i} className="hub-try-row">
              <span className={`num ${i === 2 ? "amber" : ""}`}>{i + 1}</span>
              <div><p className="say">{t.say}</p><p className="what">{t.what}</p></div>
            </div>
          ))}
        </div></div>

      <footer className="hub-foot">
        <span>Each visit gets its own demo job, so you always start fresh. Stock, job cards and escalations are mock data.</span>
        <span>Gemini Live API on Vertex AI · Cloud Run</span>
      </footer>
    </div>
  );
}

export function DemoSplit({ jobId }: { jobId: string }) {
  const [busy, setBusy] = useState(false);
  const fresh = async () => {
    setBusy(true);
    try {
      location.href = `/demo/${encodeURIComponent(await newDemoJob())}`;
    } catch {
      setBusy(false);
    }
  };
  const job = encodeURIComponent(jobId);
  return (
    <div className="split">
      <header className="split-top">
        <a href="/" className="muted">← Hub</a>
        <Mark />
        <span className="hub-sub">Your job: {jobId} · two people, one shared job</span>
        <span className="split-spacer" />
        <span className="hub-mock">Demo · mock data</span>
        <button className="btn secondary small-btn" onClick={fresh} disabled={busy}>{busy ? "Starting…" : "Start over"}</button>
      </header>
      <div className="split-body">
        <aside className="split-try">
          <p className="hub-label">Try saying</p>
          {TRY.map((t, i) => (
            <div key={i} className="hub-try-row">
              <span className={`num ${i === 2 ? "amber" : ""}`}>{i + 1}</span>
              <div><p className="say">{t.say}</p></div>
            </div>
          ))}
          <div className="hub-try-row step4">
            <span className="num amber">4</span>
            <div><p className="say">Now be the senior: press “Accept” on the right, and watch the technician’s chat history.</p></div>
          </div>
          <p className="muted small split-note">Both screens share one job. What the senior does shows up in the technician’s
            chat history. Switch Hindi | English at the top of the phone.</p>
        </aside>
        <section className="split-phone">
          <p className="split-label teal">Technician · phone</p>
          <div className="phone-frame">
            <iframe title="Technician app" src={`/j/${job}`} allow="microphone; autoplay; screen-wake-lock" />
          </div>
        </section>
        <section className="split-senior">
          <p className="split-label amber">Senior engineer · supervisor page</p>
          <iframe title="Supervisor page" src={`/console/?job=${job}`} />
        </section>
      </div>
    </div>
  );
}
