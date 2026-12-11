// The job's saved chat history (GET /jobs/{job_id}/timeline) and the Hindi | English labels.
// Hindi here means Hindi as technicians type it: Roman letters, English technical words.

export type Lang = "hi-IN" | "en-IN";

export type TimelineItem =
  | { kind: "message"; at: string; speaker: "technician" | "agent"; text: string }
  | { kind: "test"; at: string; test: string; value: number; unit: string; rated_value: number; verdict: "PASS" | "FAIL" }
  | { kind: "part"; at: string; request_id: string; part_name: string; source_location: string }
  | { kind: "escalation"; at: string; escalation_id: string; summary: string }
  | { kind: "escalation_accepted"; at: string; escalation_id: string; technician: string };

export type Tone = "red" | "green" | "amber" | "teal";

const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export async function fetchTimeline(jobId: string): Promise<TimelineItem[]> {
  const res = await fetch(`${API}/jobs/${encodeURIComponent(jobId)}/timeline`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

const UNITS: Record<string, string> = { uF: "µF", ohm: "Ω", kohm: "kΩ" };
const pretty = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** One event line for the history, in the chosen language. Messages are shown as spoken. */
export function eventLine(item: TimelineItem, lang: Lang): { text: string; tone: Tone } | null {
  const hi = lang === "hi-IN";
  switch (item.kind) {
    case "test": {
      const u = UNITS[item.unit] ?? item.unit;
      const ok = item.verdict === "PASS";
      return {
        tone: ok ? "green" : "red",
        text: hi
          ? `Test · ${pretty(item.test)} ${item.value} ${u}, chahiye ${item.rated_value} · ${item.verdict}`
          : `Test · ${pretty(item.test)} ${item.value} ${u}, needs ${item.rated_value} · ${item.verdict}`,
      };
    }
    case "part":
      return {
        tone: "green",
        text: hi
          ? `Parts request ${item.request_id} ho gaya · ${item.part_name} · ${item.source_location}`
          : `Parts request ${item.request_id} raised · ${item.part_name} · ${item.source_location}`,
      };
    case "escalation":
      return { tone: "amber", text: hi ? `Senior engineer ko bheja · ${item.escalation_id}` : `Sent to a senior engineer · ${item.escalation_id}` };
    case "escalation_accepted":
      return {
        tone: "teal",
        text: hi ? "Senior engineer ne accept kiya · aapko call aa raha hai" : "A senior engineer accepted · calling you now",
      };
    default:
      return null;
  }
}

/** Screen labels. Only what the technician reads at a glance; the conversation itself is not translated. */
export const T: Record<string, { "hi-IN": string; "en-IN": string }> = {
  listening: { "hi-IN": "Sun raha hoon", "en-IN": "Listening" },
  thinking: { "hi-IN": "Soch raha hoon", "en-IN": "Thinking" },
  speaking: { "hi-IN": "Bol raha hoon", "en-IN": "Speaking" },
  reconnecting: { "hi-IN": "Phir se jud raha hoon", "en-IN": "Reconnecting" },
  paused: { "hi-IN": "Ruka hua", "en-IN": "Paused" },
  ended: { "hi-IN": "Session khatam", "en-IN": "Session ended" },
  history: { "hi-IN": "Baatcheet · is job ki", "en-IN": "Chat history · this job" },
  saved: { "hi-IN": "Saved hai", "en-IN": "Saved" },
  empty: { "hi-IN": "Abhi tak kuch nahi. Bolo, kya problem hai?", "en-IN": "Nothing yet. Tell FixSathi what the problem is." },
  you: { "hi-IN": "Aap", "en-IN": "You" },
  waiting: { "hi-IN": "Aapka intezaar", "en-IN": "Waiting for you" },
  idleStep: { "hi-IN": "Bolo, kya problem hai?", "en-IN": "What's the problem?" },
  idleHint: { "hi-IN": "Jaise: “outdoor fan nahi chal raha”", "en-IN": "For example: “outdoor fan is not running”" },
  now: { "hi-IN": "Abhi yeh karo", "en-IN": "Do this now" },
  confirm: { "hi-IN": "Confirm karne ke liye “haan” bolo, cancel ke liye “nahi”.", "en-IN": "Say “yes” to confirm or “no” to cancel." },
  needsOk: { "hi-IN": "Aapka OK chahiye", "en-IN": "Needs your OK" },
  safety: { "hi-IN": "Pehle safety", "en-IN": "Safety first" },
  pause: { "hi-IN": "Roko", "en-IN": "Pause" },
  resume: { "hi-IN": "Chalu karo", "en-IN": "Resume" },
  end: { "hi-IN": "Khatam", "en-IN": "End" },
  reply: { "hi-IN": "jawab", "en-IN": "reply" },
  introTitle: { "hi-IN": "Haath free, bas bolo", "en-IN": "Hands-free repair assistant" },
  introText: { "hi-IN": "Problem Hindi ya English mein batao. FixSathi manual aur purane repair dekh ke ek ek test karwata hai.",
               "en-IN": "Describe the fault in Hindi or English. FixSathi checks the manual and past repairs, and walks you through the tests." },
  startJob: { "hi-IN": "Job shuru karo", "en-IN": "Start job" },
  tapOnce: { "hi-IN": "Mic ke liye ek baar dabao. Phir bas bolo.", "en-IN": "Tap once to allow the mic. After that, just talk." },
  introFoot: { "hi-IN": "Bluetooth earphone chalega · job ke time screen on rahegi", "en-IN": "Works with Bluetooth earphones · Screen stays on during the job" },
  reconnectNote: { "hi-IN": "Network gaya. Phir se jud raha hoon, job save hai.", "en-IN": "Network dropped. Reconnecting, your job is kept." },
};

export function t(key: string, lang: Lang): string {
  return T[key]?.[lang] ?? key;
}
