"""Turn data/ files into search chunks (card B). Owner: Karan.

Each chunk keeps the name of the section it came from, because the app shows that name as the
source and the eval scores on it.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 1500          # one chunk: about a page-third of a manual, enough for a test procedure
OVERLAP = 200             # carried into the next window so a step list is not cut blind
KEEP_WHOLE = ("outdoor fan",)   # sections about these stay one chunk (card B: the troubleshooting flow)
KEEP_WHOLE_MAX = 5000


@dataclass
class Chunk:
    source_type: str      # manual | bulletin | ticket
    title: str
    section: str
    text: str


# ------------------------------------------------------------------ manual (PDF)
HEADING = re.compile(
    r"^\s*(?:(?:\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+[A-Za-z]{2}.{1,70}"   # "5.3 Troubleshooting", "7 Outdoor unit"
    r"|[A-Z][A-Z0-9 /&()\-,:]{4,70})\s*$"                            # "TROUBLESHOOTING", "OUTDOOR FAN MOTOR"
)
WORD = re.compile(r"[A-Za-z]{4,}")


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 75 or s.endswith((".", ",", ";")) or sum(c.isdigit() for c in s) > len(s) / 2:
        return False
    if not (HEADING.match(s) and WORD.search(s)):
        return False
    # "5. Using the vacuum pump, evacuate the system for" is a procedure step, not a heading:
    # a single-number heading is a short title; "2.14 Leak detection methods" may be longer
    if re.match(r"^\d{1,2}\.?\s", s) and (len(s.split()) > 6 or "," in s):
        return False
    return True


def split_sections(pages: list[str]) -> list[tuple[str, str]]:
    """(section name, text) in reading order. Text before the first heading goes under 'Introduction'."""
    sections: list[tuple[str, list[str]]] = [("Introduction", [])]
    for page in pages:
        for line in page.splitlines():
            if is_heading(line):
                sections.append((" ".join(line.split()), []))
            elif line.strip():
                sections[-1][1].append(line.strip())
    return [(name, "\n".join(body)) for name, body in sections if len("\n".join(body)) >= 40]


def windows(text: str, size: int = MAX_CHARS, overlap: int = OVERLAP) -> list[str]:
    """Split long text on paragraph or sentence ends, about `size` characters each."""
    if len(text) <= size:
        return [text]
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            cut = max(text.rfind("\n", start + size // 2, end), text.rfind(". ", start + size // 2, end))
            end = cut + 1 if cut > 0 else end
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [w for w in out if w]


def chunk_manual_pages(pages: list[str], title: str) -> list[Chunk]:
    chunks = []
    for name, text in split_sections(pages):
        whole = any(k in (name + " " + text[:300]).lower() for k in KEEP_WHOLE) and len(text) <= KEEP_WHOLE_MAX
        parts = [text] if whole else windows(text)
        for i, part in enumerate(parts):
            section = name if len(parts) == 1 else f"{name} (part {i + 1})"
            chunks.append(Chunk("manual", title, section, part))
    return chunks


def read_pdf_pages(path: Path) -> list[str]:
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(str(path)).pages]


def manual_title(path: Path) -> str:
    import os
    if os.getenv("MANUAL_TITLE"):          # e.g. "Midea XTREME ONOFF R32 service manual"
        return os.environ["MANUAL_TITLE"]
    try:
        from pypdf import PdfReader
        meta = PdfReader(str(path)).metadata
        if meta and meta.title and len(meta.title.strip()) > 3:
            return meta.title.strip()
    except Exception:  # noqa: BLE001
        pass
    return path.stem.replace("_", " ").replace("-", " ").title()


# ------------------------------------------------------------------ bulletin (markdown)
def chunk_bulletin(md: str) -> list[Chunk]:
    title = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "Service bulletin")
    chunks, name, body = [], None, []

    def flush():
        if name and "\n".join(body).strip():
            for i, part in enumerate(windows("\n".join(body).strip())):
                chunks.append(Chunk("bulletin", title, name if i == 0 else f"{name} (part {i + 1})", part))

    for line in md.splitlines():
        if line.startswith("## "):
            flush()
            name, body = line[3:].strip(), []
        elif not line.startswith("# "):
            body.append(line)
    flush()
    return chunks


# ------------------------------------------------------------------ tickets (jsonl)
def ticket_text(t: dict) -> str:
    tests = "; ".join(f"{x['test']} {x['value']} {x['unit']} vs {x['rated_value']} rated: {x['verdict']}"
                      for x in t.get("tests_done", []))
    lines = [f"{t.get('appliance', '')} ({t.get('unit_type', '')}, {t.get('brand', '')})"
             + (f", error {t['error_code']}" if t.get("error_code") else ""),
             f"Symptom: {t.get('symptom', '')}",
             f"Tests: {tests}" if tests else "",
             f"Root cause: {t.get('root_cause', '')}",
             f"Fix: {t.get('fix', '')}" + (f" (parts {', '.join(t['parts'])})" if t.get("parts") else ""),
             "Fixed on first visit." if t.get("first_visit_fix") else "Needed a second visit."]
    return "\n".join(l for l in lines if l)


def chunk_tickets(jsonl: str) -> list[Chunk]:
    chunks = []
    for n, line in enumerate(jsonl.splitlines(), 1):
        if not line.strip():
            continue
        try:
            t = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"tickets.jsonl line {n}: {e}") from e
        tid = t["ticket_id"]
        chunks.append(Chunk("ticket", f"Past ticket {tid} (synthetic)", tid, ticket_text(t)))
    return chunks


# ------------------------------------------------------------------ everything in data/
def load_all(data_dir: Path) -> list[Chunk]:
    from backend.knowledge.fault_tables import fault_table_chunks
    chunks: list[Chunk] = []
    for pdf in sorted(data_dir.glob("*.pdf")):
        title = manual_title(pdf)
        table_chunks, table_pages = fault_table_chunks(pdf)     # one chunk per symptom row
        chunks += [Chunk("manual", title, section, text) for section, text in table_chunks]
        pages = [p if i not in table_pages else "" for i, p in enumerate(read_pdf_pages(pdf))]
        chunks += chunk_manual_pages(pages, title)
    for md in sorted(data_dir.glob("bulletin*.md")):
        chunks += chunk_bulletin(md.read_text(encoding="utf-8"))
    tickets = data_dir / "tickets.jsonl"
    if tickets.exists():
        chunks += chunk_tickets(tickets.read_text(encoding="utf-8"))
    return chunks
