// Pure screen state built from agent events. Tested in state.test.ts.
import type { AgentEvent, Job, Status, StepKind } from "./events";

export type Line = { key: string; turn_id: number; speaker: "technician" | "agent"; text: string; final: boolean };
export type Action = {
  action_id: string;
  tool: string;
  params: Record<string, unknown>;
  readback: string;
  phase: "proposed" | "done" | "cancelled";
  result?: Record<string, unknown>;
};

export type Connection = "idle" | "connecting" | "open" | "reconnecting" | "ended";

export type ViewState = {
  connection: Connection;
  sessionId: string | null;
  resumeHandle: string | null;
  resumed: boolean;
  job: Job | null;
  status: Status | null;
  lines: Line[];
  step: { turn_id: number; text: string; kind: StepKind } | null;
  safety: { turn_id: number; refrigerant: string; steps: string[]; seq: number } | null;
  stepSeq: number;
  testResult: Extract<AgentEvent, { type: "test_result" }> | null;
  action: Action | null;
  sources: Extract<AgentEvent, { type: "source" }>[];
  escalated: Extract<AgentEvent, { type: "escalated" }> | null;
  latency: Extract<AgentEvent, { type: "latency" }> | null;
  error: { code: string; message: string } | null;
  interruptions: number;
};

export const initialState: ViewState = {
  connection: "idle",
  sessionId: null,
  resumeHandle: null,
  resumed: false,
  job: null,
  status: null,
  lines: [],
  step: null,
  safety: null,
  stepSeq: 0,
  testResult: null,
  action: null,
  sources: [],
  escalated: null,
  latency: null,
  error: null,
  interruptions: 0,
};

const MAX_LINES = 6;

export type Msg = { kind: "event"; event: AgentEvent } | { kind: "connection"; connection: Connection };

export function reduce(s: ViewState, msg: Msg): ViewState {
  if (msg.kind === "connection") return { ...s, connection: msg.connection };
  const e = msg.event;
  switch (e.type) {
    case "session_ready":
      return { ...s, connection: "open", sessionId: e.session_id, resumeHandle: e.resume_handle ?? s.resumeHandle,
               resumed: e.resumed, job: e.job, error: null };
    case "status":
      return { ...s, status: e.state, connection: e.state === "ended" ? "ended" : s.connection };
    case "transcript": {
      const key = `${e.turn_id}:${e.speaker}`;
      const line: Line = { key, turn_id: e.turn_id, speaker: e.speaker, text: e.text, final: e.final };
      const idx = s.lines.findIndex((l) => l.key === key && !l.final);
      const lines = idx >= 0 ? s.lines.map((l, i) => (i === idx ? line : l)) : [...s.lines, line];
      return { ...s, lines: lines.slice(-MAX_LINES) };
    }
    case "interrupted":
      return { ...s, interruptions: s.interruptions + 1, status: "listening" };
    case "safety":
      // Shown with the step that follows it (contract: safety is always sent before that step).
      return { ...s, safety: { turn_id: e.turn_id, refrigerant: e.refrigerant, steps: e.steps, seq: s.stepSeq + 1 } };
    case "step":
      return { ...s, step: { turn_id: e.turn_id, text: e.text, kind: e.kind }, stepSeq: s.stepSeq + 1 };
    case "source": {
      const sameTurn = s.sources.length && s.sources[0].turn_id === e.turn_id ? s.sources : [];
      return { ...s, sources: [...sameTurn, e].slice(0, 3) };
    }
    case "test_result":
      return { ...s, testResult: e };
    case "action_proposed":
      return { ...s, action: { action_id: e.action_id, tool: e.tool, params: e.params, readback: e.readback, phase: "proposed" } };
    case "action_done": {
      const base = s.action && s.action.action_id === e.action_id
        ? s.action
        : { action_id: e.action_id, tool: e.tool, params: {}, readback: "" };
      return { ...s, action: { ...base, phase: e.ok ? "done" : "cancelled", result: e.result } };
    }
    case "escalated":
      return { ...s, escalated: e };
    case "latency":
      return { ...s, latency: e };
    case "error":
      return { ...s, error: { code: e.code, message: e.message } };
    default:
      return s; // unknown event types are ignored (contract rule)
  }
}

/** The safety card belongs to the current step if it was sent right before it. */
export function safetyVisible(s: ViewState): boolean {
  return !!s.safety && s.safety.seq >= s.stepSeq;
}

export const TOOL_LABELS: Record<string, string> = {
  create_parts_request: "Parts request",
  update_job_card: "Job card update",
  escalate_to_senior: "Send to senior engineer",
};
