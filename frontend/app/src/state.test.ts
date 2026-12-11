import { describe, expect, it } from "vitest";
import fixture from "../../../contracts/fixtures/demo_events.json";
import type { AgentEvent } from "./events";
import { initialState, reduce, safetyVisible, type ViewState } from "./state";

const events = (fixture as { events: { event: AgentEvent }[] }).events.map((i) => i.event);
const run = (evs: AgentEvent[], from: ViewState = initialState) =>
  evs.reduce((s, e) => reduce(s, { kind: "event", event: e }), from);

describe("screen state from the v2 demo fixture", () => {
  it("ends with the escalation, the last refrigerant step and its safety card", () => {
    const s = run(events);
    expect(s.job?.job_id).toBe("4821");
    expect(s.status).toBe("ended");
    expect(s.step?.kind).toBe("refrigerant");
    expect(safetyVisible(s)).toBe(true);
    expect(s.escalated?.escalation_id).toBeTruthy();
    expect(s.interruptions).toBe(1);
  });

  it("shows FAIL and a done parts request after the capacitor reading", () => {
    const upTo = events.findIndex((e) => e.type === "action_done");
    const s = run(events.slice(0, upTo + 1));
    expect(s.testResult?.verdict).toBe("FAIL");
    expect(s.action?.tool).toBe("create_parts_request");
    expect(s.action?.phase).toBe("done");
  });

  it("shows the safety card with the first electrical step", () => {
    const upTo = events.findIndex((e) => e.type === "step");
    const s = run(events.slice(0, upTo + 1));
    expect(s.step?.kind).toBe("electrical");
    expect(safetyVisible(s)).toBe(true);
    const later = reduce(s, { kind: "event", event: { type: "step", turn_id: 9, text: "Next", kind: "check" } });
    expect(safetyVisible(later)).toBe(false);
  });
});

describe("reducer rules", () => {
  it("replaces a partial transcript line with its final version", () => {
    const s = run([
      { type: "transcript", turn_id: 1, speaker: "technician", text: "outdoor", final: false },
      { type: "transcript", turn_id: 1, speaker: "technician", text: "outdoor fan nahi chal raha", final: true },
    ]);
    expect(s.lines).toHaveLength(1);
    expect(s.lines[0].text).toBe("outdoor fan nahi chal raha");
  });

  it("ignores unknown event types", () => {
    const s = reduce(initialState, { kind: "event", event: { type: "something_new" } as unknown as AgentEvent });
    expect(s).toBe(initialState);
  });

  it("marks a cancelled action", () => {
    const s = run([
      { type: "action_proposed", action_id: "a1", tool: "create_parts_request", params: {}, readback: "Order karun?" },
      { type: "action_done", action_id: "a1", tool: "create_parts_request", ok: false, cancelled: true, result: { reason: "technician_said_no" } },
    ]);
    expect(s.action?.phase).toBe("cancelled");
  });
});
