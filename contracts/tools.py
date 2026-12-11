"""Tool contract (v2): the 7 functions the agent can call. Owner: Karan.

- Signatures, return shapes, verdict rule and DECLARATIONS are the contract.
- Bodies here are STUBS with canned data, so Feature A can be built before B and D
  exist. Real versions: backend/knowledge (search_knowledge, B), backend/agent
  (show_step, A), backend/actions (the other 5, D). They must return exactly these shapes.
- GATED_TOOLS run only after the read-back gate hears a spoken yes (backend/agent).
- record_test_result is a low-risk write: no read-back, but always logged.
- Core rule: never propose a part from an error code or symptom alone; a test reading
  that fails comes first.
"""
from __future__ import annotations

from typing import TypedDict


class Chunk(TypedDict):
    source_type: str      # "manual" | "bulletin" | "ticket"
    title: str
    section: str          # manual section, bulletin id or ticket id
    text: str
    score: float          # cosine similarity, 0..1, higher is better


class SearchResult(TypedDict):
    grounded: bool        # True only if the top chunk's score >= GROUNDED_THRESHOLD
    chunks: list[Chunk]


class StepResult(TypedDict):
    ok: bool
    safety_first: list[str]   # non-empty: read these aloud BEFORE the step (backend safety rule)


class TestResult(TypedDict):
    result_id: str
    test: str
    value: float
    unit: str
    rated_value: float
    verdict: str          # "PASS" | "FAIL"
    mock: bool


class StockResult(TypedDict):
    part_code: str
    part_name: str
    quantity: int
    location_type: str    # "van" | "warehouse"
    location: str         # e.g. "Van: Ravi" or "Koramangala service centre"
    distance_km: float    # 0 for the technician's own van
    mock: bool


class PartsRequest(TypedDict):
    request_id: str
    job_id: str
    part_code: str
    quantity: int
    source_location: str
    status: str           # "raised"
    mock: bool


class JobCard(TypedDict):
    job_id: str
    diagnosis: str
    status: str           # "open" | "parts_ordered" | "escalated" | "closed"
    notes: str
    mock: bool


class Escalation(TypedDict):
    escalation_id: str
    job_id: str
    status: str           # "new" | "accepted"
    mock: bool


# ----------------------------------------------------------------- shared rules
GROUNDED_THRESHOLD = 0.66        # set on the real eval: off-topic max 0.65, answerable 10th pct 0.69
TEST_TOLERANCE = 0.10            # a reading outside rated +/-10% is a FAIL
STEP_KINDS = {"check", "electrical", "refrigerant"}

READ_TOOLS = {"search_knowledge", "check_part_stock"}
AGENT_TOOLS = {"show_step"}                      # handled inside the agent, no DB write
LOGGED_WRITE_TOOLS = {"record_test_result"}      # write, no read-back, always logged
GATED_TOOLS = {"create_parts_request", "update_job_card", "escalate_to_senior"}
ALL_TOOLS = READ_TOOLS | AGENT_TOOLS | LOGGED_WRITE_TOOLS | GATED_TOOLS


def verdict_for(value: float, rated_value: float, tolerance: float = TEST_TOLERANCE) -> str:
    """The one pass/fail rule for test readings. D and A2 both use this."""
    if rated_value <= 0:
        raise ValueError("rated_value must be positive")
    return "PASS" if abs(value - rated_value) <= tolerance * rated_value else "FAIL"


# ------------------------------------------------------------------------ stubs

def search_knowledge(query: str, top_k: int = 3) -> SearchResult:
    """Search manuals, bulletins and past tickets. Works for Hinglish/Tanglish queries."""
    chunks = [
        Chunk(source_type="manual", title="Midea XTREME ONOFF R32 service manual (mock stub)",
              section="Field maintenance: Condenser (Outdoor) fan will not start",
              text="Condenser (Outdoor) fan will not start. Shorted or open capacitor: check "
                   "capacitor with tester (rated value on the capacitor label). Shorted or "
                   "grounded fan motor: check resistance with multimeter. Faulty magnetic "
                   "contactor for fan. Loose connections. Low voltage.",
              score=0.84),
        Chunk(source_type="ticket", title="Past ticket T-118 (mock)", section="T-118",
              text="Outdoor fan not running; capacitor read 0.4 uF vs 2.5 uF rated; "
                   "replaced capacitor; motor OK; fixed first visit.", score=0.71),
    ][:top_k]
    return SearchResult(grounded=bool(chunks) and chunks[0]["score"] >= GROUNDED_THRESHOLD,
                        chunks=chunks)


def show_step(text: str, kind: str) -> StepResult:
    """Put one instruction in the big-text panel. Call BEFORE speaking the step.

    The real version (backend/agent) applies the safety rule: on the first electrical or
    refrigerant step of the session, and on every refrigerant step, it returns the safety
    steps in `safety_first` and sends the `safety` event before the `step` event.
    """
    return StepResult(ok=True, safety_first=[])


def record_test_result(job_id: str, test: str, value: float, unit: str, rated_value: float) -> TestResult:
    """LOGGED WRITE. Save a test reading the technician reports and judge it."""
    return TestResult(result_id="TR-STUB", test=test, value=value, unit=unit,
                      rated_value=rated_value, verdict=verdict_for(value, rated_value), mock=True)


def check_part_stock(part_code: str, location: str) -> StockResult:
    """Stock of a part: the technician's van first, then the nearest warehouse to `location`."""
    return StockResult(part_code=part_code, part_name="Fan capacitor 2.5 uF", quantity=2,
                       location_type="van", location="Van: Ravi", distance_km=0.0, mock=True)


def create_parts_request(job_id: str, part_code: str, quantity: int, source_location: str) -> PartsRequest:
    """GATED WRITE. Raise a parts request for a job."""
    return PartsRequest(request_id="PR-STUB", job_id=job_id, part_code=part_code, quantity=quantity,
                        source_location=source_location, status="raised", mock=True)


def update_job_card(job_id: str, diagnosis: str, status: str, notes: str = "") -> JobCard:
    """GATED WRITE. Update the job card's diagnosis, status and notes (test results, part used)."""
    return JobCard(job_id=job_id, diagnosis=diagnosis, status=status, notes=notes, mock=True)


def escalate_to_senior(job_id: str, summary: str, reason: str) -> Escalation:
    """GATED WRITE. Hand the job to a senior engineer with a short summary."""
    return Escalation(escalation_id="E-STUB", job_id=job_id, status="new", mock=True)


STUBS = {
    "search_knowledge": search_knowledge,
    "show_step": show_step,
    "record_test_result": record_test_result,
    "check_part_stock": check_part_stock,
    "create_parts_request": create_parts_request,
    "update_job_card": update_job_card,
    "escalate_to_senior": escalate_to_senior,
}


# --------------------------------------------- Gemini function declarations
# JSON-schema dicts; pass to google-genai as types.FunctionDeclaration(**decl).

DECLARATIONS = [
    {
        "name": "search_knowledge",
        "description": "Search AC service manuals, service bulletins and past repair tickets. Call this "
                       "before any repair step. If the result has grounded=false, do not guess: offer to "
                       "escalate to a senior engineer. The query can be Hinglish, Tanglish or English.",
        "parameters": {"type": "OBJECT", "properties": {
            "query": {"type": "STRING", "description": "The symptom in the technician's words, plus model, unit type and error code if any."},
            "top_k": {"type": "INTEGER", "description": "How many results, default 3."}},
            "required": ["query"]},
    },
    {
        "name": "show_step",
        "description": "Show the ONE instruction the technician should do now, in big text. Call it BEFORE "
                       "you say the step. If the response has safety_first, read those safety steps aloud "
                       "first, then the step. kind: check (look or listen only, no touching parts), electrical "
                       "(touching or measuring wiring, capacitor, motor, PCB), refrigerant (gas, brazing, "
                       "piping, pressure). Measuring a capacitor is electrical.",
        "parameters": {"type": "OBJECT", "properties": {
            "text": {"type": "STRING", "description": "Short instruction, max 8 words, technician's language."},
            "kind": {"type": "STRING", "enum": ["check", "electrical", "refrigerant"]}},
            "required": ["text", "kind"]},
    },
    {
        "name": "record_test_result",
        "description": "Save a test reading the technician reports (e.g. capacitor uF, winding ohms) and get "
                       "PASS or FAIL against the rated value. Only propose a part after a FAIL.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"}, "test": {"type": "STRING", "description": "e.g. fan_capacitor"},
            "value": {"type": "NUMBER"}, "unit": {"type": "STRING", "description": "e.g. uF, ohm, V"},
            "rated_value": {"type": "NUMBER", "description": "From the manual or the part label."}},
            "required": ["job_id", "test", "value", "unit", "rated_value"]},
    },
    {
        "name": "check_part_stock",
        "description": "Check a spare part: the technician's van first, then the nearest warehouse.",
        "parameters": {"type": "OBJECT", "properties": {
            "part_code": {"type": "STRING"},
            "location": {"type": "STRING", "description": "Area of the current job."}},
            "required": ["part_code", "location"]},
    },
    {
        "name": "create_parts_request",
        "description": "Raise a parts request for the job, only after a FAIL test result and after "
                       "check_part_stock: use the part_code and location it returned. The system reads it "
                       "back and waits for the technician's yes; you will be told the result. Do not call "
                       "it again for the same part.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"}, "part_code": {"type": "STRING"},
            "quantity": {"type": "INTEGER"},
            "source_location": {"type": "STRING", "description": "Van or warehouse from check_part_stock."}},
            "required": ["job_id", "part_code", "quantity", "source_location"]},
    },
    {
        "name": "update_job_card",
        "description": "Update the job card with diagnosis, status and notes (test results, part used). "
                       "The system reads it back and waits for a yes; you will be told the result.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"}, "diagnosis": {"type": "STRING"},
            "status": {"type": "STRING", "enum": ["open", "parts_ordered", "escalated", "closed"]},
            "notes": {"type": "STRING"}},
            "required": ["job_id", "diagnosis", "status"]},
    },
    {
        "name": "escalate_to_senior",
        "description": "Hand the job to a senior engineer when search is not grounded, the same question "
                       "comes twice, the audio is too unclear, or the technician asks for a senior. The "
                       "system reads it back and waits for a yes.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"},
            "summary": {"type": "STRING", "description": "2-3 lines: unit, symptom, tests done and readings."},
            "reason": {"type": "STRING", "enum": ["no_grounded_source", "asked_twice", "unclear_audio", "technician_request"]}},
            "required": ["job_id", "summary", "reason"]},
    },
]
