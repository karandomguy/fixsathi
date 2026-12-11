// The one submitted link. "/" is the hub; "/demo/<job>" puts both people of one job side by side.
import { useEffect, useState } from "react";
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
  // One demo job per hub visit, made up front: every option opens in its own tab on that same job,
  // so the senior's "Accept" in one tab is heard in the technician's tab.
  const [job, setJob] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const make = () => {
    setJob(null);
    setError(null);
    newDemoJob().then(setJob).catch((e) => setError(`Could not start a demo job (${(e as Error).message}). Reload to try again.`));
  };
  useEffect(make, []);

  const j = job ? encodeURIComponent(job) : "";
  const tab = { target: "_blank", rel: "noopener" } as const;
  const off = job ? {} : { "aria-disabled": true, onClick: (e: React.MouseEvent) => e.preventDefault() };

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
            <a className={`hub-start ${job ? "" : "off"}`} href={`/demo/${j}`} {...tab} {...off}>
              <Icon name="mic" size={20} />{job ? "Start the live demo" : "Preparing…"}
            </a>
            <span className="muted">Both screens side by side, in a new tab<br />Allow the mic · about 2 minutes</span>
          </div>
          <p className="hub-q narrow-only">Who are you in this demo?</p>
        </div>
        <div className="wide-only hub-try-side">{TRY_CARD}</div>
      </section>

      {error && <p className="notice err"><Icon name="x" size={16} />{error}</p>}

      <section className="hub-roles">
        <a className={`role tech ${job ? "" : "off"}`} href={`/j/${j}`} {...tab} {...off}>
          <Icon name="mic" size={24} />
          <span className="role-title">I’m the technician</span>
          <span className="role-text">Speak the fault, follow the tests, and confirm the part order by voice.</span>
          <span className="role-go">Open technician app in a new tab ↗</span>
        </a>
        <a className={`role senior ${job ? "" : "off"}`} href={`/console/?job=${j}`} {...tab} {...off}>
          <Icon name="user" size={24} />
          <span className="role-title">I’m the senior engineer</span>
          <span className="role-text">See this job’s escalation arrive live. Press “Accept &amp; call” and the technician hears it.</span>
          <span className="role-go">Open supervisor page in a new tab ↗</span>
        </a>
        <div className="role note">
          <Icon name="doc" size={24} />
          <span className="role-title">One shared demo job</span>
          <span className="role-text">Both tabs open job <b>{job ?? "…"}</b>. Open the technician first, then the senior.</span>
          <button className="linkish" onClick={make}>Start a fresh job</button>
        </div>
      </section>

      <div className="narrow-only hub-try-wrap">{TRY_CARD}</div>

      <footer className="hub-foot">
        <span>Each visit gets its own demo job, so you always start fresh. Stock, job cards and escalations are mock data.</span>
        <span>Gemini Live API on Vertex AI · Cloud Run</span>
      </footer>
    </div>
  );
}

const TRY_CARD = (
  <div className="hub-try">
    <p className="hub-label">What to try · say these out loud</p>
    {TRY.map((t, i) => (
      <div key={i} className="hub-try-row">
        <span className={`num ${i === 2 ? "amber" : ""}`}>{i + 1}</span>
        <div><p className="say">{t.say}</p><p className="what">{t.what}</p></div>
      </div>
    ))}
  </div>
);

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
