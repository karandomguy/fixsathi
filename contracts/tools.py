"""Tool contract: the 5 functions the agent can call. Owner: Karan.

- Signatures, return shapes and DECLARATIONS are the contract.
- The bodies here are STUBS with canned data, so Feature A can be built before
  Features B and D exist. Real versions live in backend/knowledge (B) and
  backend/actions (D) and must return exactly the same shapes.
- WRITE_TOOLS run only after a spoken read-back and a "yes" (gate in backend/agent).
"""
from __future__ import annotations

from typing import TypedDict


class Chunk(TypedDict):
    source_type: str      # "manual" | "bulletin" | "ticket"
    title: str
    section: str          # manual section, bulletin id or ticket id
    text: str
    score: float          # 0..1, higher is better


class StockResult(TypedDict):
    part_code: str
    part_name: str
    quantity: int
    warehouse: str
    distance_km: float
    mock: bool


class PartsRequest(TypedDict):
    request_id: str
    job_id: str
    part_code: str
    quantity: int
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


READ_TOOLS = {"search_knowledge", "check_part_stock"}
WRITE_TOOLS = {"create_parts_request", "update_job_card", "escalate_to_senior"}


# ---------------------------------------------------------------- stubs

def search_knowledge(query: str, top_k: int = 3) -> list[Chunk]:
    """Search manuals, bulletins and past tickets. Works for Hinglish/Tanglish queries."""
    return [
        Chunk(source_type="manual", title="Inverter split AC service manual",
              section="6.2 Error code E5",
              text="E5: outdoor fan motor fault. Check fan motor supply and capacitor; replace motor if winding is open.",
              score=0.86),
        Chunk(source_type="ticket", title="Past ticket T-118", section="T-118",
              text="E5 on 1.5T inverter, fan motor winding open, replaced FM-15I, fixed.", score=0.74),
    ][:top_k]


def check_part_stock(part_code: str, location: str) -> StockResult:
    """Stock of a part at the warehouse nearest to `location`."""
    return StockResult(part_code=part_code, part_name="Outdoor fan motor", quantity=4,
                       warehouse="Koramangala service centre", distance_km=3.2, mock=True)


def create_parts_request(job_id: str, part_code: str, quantity: int = 1) -> PartsRequest:
    """WRITE. Raise a parts request for a job."""
    return PartsRequest(request_id="PR-STUB", job_id=job_id, part_code=part_code,
                        quantity=quantity, status="raised", mock=True)


def update_job_card(job_id: str, diagnosis: str, status: str, notes: str = "") -> JobCard:
    """WRITE. Update the job card's diagnosis and status."""
    return JobCard(job_id=job_id, diagnosis=diagnosis, status=status, notes=notes, mock=True)


def escalate_to_senior(job_id: str, summary: str, reason: str) -> Escalation:
    """WRITE. Hand the job to a senior engineer with a short summary."""
    return Escalation(escalation_id="E-STUB", job_id=job_id, status="new", mock=True)


STUBS = {
    "search_knowledge": search_knowledge,
    "check_part_stock": check_part_stock,
    "create_parts_request": create_parts_request,
    "update_job_card": update_job_card,
    "escalate_to_senior": escalate_to_senior,
}


# ------------------------------------------- Gemini function declarations
# Plain JSON-schema dicts so they can be passed to google-genai as
# types.FunctionDeclaration(**decl).

DECLARATIONS = [
    {
        "name": "search_knowledge",
        "description": "Search AC service manuals, service bulletins and past repair tickets. "
                       "Call this before giving any repair instruction. The query can be in "
                       "Hinglish, Tanglish or English.",
        "parameters": {"type": "OBJECT", "properties": {
            "query": {"type": "STRING", "description": "The fault in the technician's words, plus model and error code."},
            "top_k": {"type": "INTEGER", "description": "How many results, default 3."}},
            "required": ["query"]},
    },
    {
        "name": "check_part_stock",
        "description": "Check if a spare part is in stock at the nearest service-centre warehouse.",
        "parameters": {"type": "OBJECT", "properties": {
            "part_code": {"type": "STRING"},
            "location": {"type": "STRING", "description": "Area of the current job."}},
            "required": ["part_code", "location"]},
    },
    {
        "name": "create_parts_request",
        "description": "Raise a parts request for the job. Only after the technician has confirmed by voice.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"}, "part_code": {"type": "STRING"},
            "quantity": {"type": "INTEGER"}},
            "required": ["job_id", "part_code"]},
    },
    {
        "name": "update_job_card",
        "description": "Update the job card with the diagnosis and status. Only after the technician has confirmed by voice.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"}, "diagnosis": {"type": "STRING"},
            "status": {"type": "STRING", "enum": ["open", "parts_ordered", "escalated", "closed"]},
            "notes": {"type": "STRING"}},
            "required": ["job_id", "diagnosis", "status"]},
    },
    {
        "name": "escalate_to_senior",
        "description": "Hand the job to a senior engineer when there is no grounded answer, the same "
                       "question comes twice, the audio is too unclear, or the technician asks for a senior.",
        "parameters": {"type": "OBJECT", "properties": {
            "job_id": {"type": "STRING"},
            "summary": {"type": "STRING", "description": "2-3 lines: appliance, fault, what was tried."},
            "reason": {"type": "STRING", "enum": ["no_grounded_source", "asked_twice", "unclear_audio", "technician_request"]}},
            "required": ["job_id", "summary", "reason"]},
    },
]
