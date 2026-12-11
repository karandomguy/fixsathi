// Event shapes from contracts/ws_events.md (v2). Unknown types are ignored.

export type Job = {
  job_id: string;
  customer_area: string;
  appliance: string;
  unit_type: string;
  refrigerant: string;
  brand: string;
  complaint: string;
  status: string;
  mock?: boolean;
};

export type StepKind = "check" | "electrical" | "refrigerant";
export type Status = "listening" | "thinking" | "speaking" | "reconnecting" | "paused" | "ended";

export type AgentEvent =
  | { type: "session_ready"; session_id: string; resume_handle: string | null; resumed: boolean; job: Job }
  | { type: "status"; state: Status }
  | { type: "transcript"; turn_id: number; speaker: "technician" | "agent"; text: string; final: boolean }
  | { type: "interrupted"; turn_id: number }
  | { type: "step"; turn_id: number; text: string; kind: StepKind }
  | { type: "safety"; turn_id: number; refrigerant: string; steps: string[] }
  | { type: "source"; turn_id: number; source_type: string; title: string; section: string; snippet: string; score?: number }
  | { type: "test_result"; result_id: string; test: string; value: number; unit: string; rated_value: number; verdict: "PASS" | "FAIL"; mock?: boolean }
  | { type: "action_proposed"; action_id: string; tool: string; params: Record<string, unknown>; readback: string }
  | { type: "action_done"; action_id: string; tool: string; ok: boolean; cancelled: boolean; result: Record<string, unknown> }
  | { type: "escalated"; escalation_id: string; reason: string; summary: string }
  | { type: "latency"; turn_id: number; first_audio_ms: number; had_tool_call: boolean; tools: { name: string; ms: number }[]; p50_ms?: number; p95_ms?: number }
  | { type: "error"; code: string; message: string };

export function parseEvent(text: string): AgentEvent | null {
  try {
    const obj = JSON.parse(text);
    return obj && typeof obj.type === "string" ? (obj as AgentEvent) : null;
  } catch {
    return null;
  }
}
