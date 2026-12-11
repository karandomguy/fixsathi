"""Read the manual's troubleshooting grid tables into one chunk per symptom (card B). Owner: Karan.

The Midea manual's "Field Maintenance" pages are a grid: rows are symptoms ("Condenser (Outdoor)
fan will not start"), columns are causes printed sideways with their test ("Shorted or open
capacitor" -> "Check capacitor with tester"), and a star marks which causes apply. Plain text
extraction loses the star positions, so this reads character positions (pdfplumber).

Each chunk: section "Field maintenance: <symptom>", text listing the causes and their tests in the
manual's column order. Rows on several pages (causes on the electrical and refrigerant pages)
are merged.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

MARK = "☆"
TABLE_WORDS = ("Possible causes of trouble", "Test method / remedy")
CAUSE_MAX_TOP = 400        # sideways text above this line is the cause, below it the test


def _text(chars: list[dict]) -> str:
    return re.sub(r"\s+", " ", "".join(c["text"] for c in chars)).strip()


def _columns(page) -> list[dict]:
    """[{x, cause, test}] from the sideways text, left to right."""
    lines: dict[int, list] = defaultdict(list)
    for c in page.chars:
        if not c.get("upright", True):
            lines[round(c["x0"])].append(c)
    groups: list[list[int]] = []
    for x in sorted(lines):                       # wrapped lines sit a few points to the right
        if groups and x - groups[-1][-1] <= 6:
            groups[-1].append(x)
        else:
            groups.append([x])
    cols = []
    for g in groups:
        cause, test = [], []
        for x in g:
            seq = sorted(lines[x], key=lambda c: -c["top"])      # sideways: read bottom to top
            seg = [seq[0]]
            for a, b in zip(seq, seq[1:]):
                if a["top"] - b["bottom"] > 12:
                    (cause if min(s["top"] for s in seg) < CAUSE_MAX_TOP else test).append(_text(seg))
                    seg = []
                seg.append(b)
            (cause if min(s["top"] for s in seg) < CAUSE_MAX_TOP else test).append(_text(seg))
        if cause:
            cols.append({"x": g[0], "cause": " ".join(cause), "test": " ".join(test)})
    return cols


def _rows(page, cols: list[dict]) -> dict[str, list[dict]]:
    """symptom -> the columns its stars sit in."""
    words = [w for w in page.extract_words(keep_blank_chars=True, use_text_flow=False)
             if w.get("upright", True) and w["x0"] < cols[0]["x"] - 4 and MARK not in w["text"]]
    by_line: dict[int, list] = defaultdict(list)
    for w in words:
        by_line[round(w["top"])].append(w)
    labels = sorted((top, " ".join(w["text"] for w in sorted(ws, key=lambda w: w["x0"])).strip())
                    for top, ws in by_line.items())
    stars = [c for c in page.chars if c["text"] == MARK]
    rows: dict[str, list[dict]] = {}
    last = None
    for top, label in labels:
        if not label or any(t.lower() in label.lower() for t in TABLE_WORDS) or re.match(r"^\d\.", label) \
                or label.startswith("Troubleshooting"):
            continue
        row_stars = [s for s in stars if abs(s["top"] - top) < 5]
        if last and not row_stars and label[:1].islower():      # wrapped label: "... will not" / "start"
            rows[last + " " + label] = rows.pop(last)
            last = last + " " + label
            continue
        hit = []
        for s in row_stars:
            col = min(cols, key=lambda c: abs(c["x"] - s["x0"]))
            if abs(col["x"] - s["x0"]) < 8:
                hit.append(col)
        rows[label] = hit
        last = label
    return rows


# How technicians describe each row (search only; the manual's wording stays the section name).
# Specific rows first: real run 1 showed "compressor running, outdoor fan not" landing on the
# neighbouring row "Compressor and condenser (outdoor) fan will not start".
ROW_WORDS = [
    (r"^condenser \(outdoor\) fan will not start",
     "compressor is running but the outdoor unit fan is not running or not spinning; outside fan "
     "stopped, outdoor fan dead, not cooling, hot air not thrown out"),
    (r"^compressor and condenser \(outdoor\) fan will not start",
     "compressor and outdoor fan both not running, whole outdoor unit dead while the indoor unit runs"),
    (r"^compressor will not start but fans run",
     "compressor not starting or humming, fans running, no cooling"),
    (r"^evaporator \(indoor\) fan will not start", "indoor fan or blower not running, no air from the indoor unit"),
]
GENERIC_WORDS = [
    (r"will not start", "not running, not working"),
    (r"insufficient cooling", "cooling is low, not cooling enough"),
    (r"too cool", "room too cold, overcooling"),
    (r"short-cycles|shortly stops|starts up and stops frequently", "trips, keeps switching on and off"),
    (r"noisy", "making noise, sound"),
]


def field_words(symptom: str) -> str:
    s = symptom.lower().strip()
    for pat, words in ROW_WORDS:
        if re.search(pat, s):
            return words
    return "; ".join(words for pat, words in GENERIC_WORDS if re.search(pat, s))


def fault_table_chunks(pdf_path: Path) -> tuple[list[tuple[str, str]], set[int]]:
    """([(section, text)], 0-based page numbers used). Empty if the PDF has no grid tables."""
    import pdfplumber
    found: dict[tuple[str, str], list[dict]] = defaultdict(list)
    order: list[tuple[str, str]] = []
    used: set[int] = set()
    with pdfplumber.open(str(pdf_path)) as pdf:
        for i, page in enumerate(pdf.pages):
            head = page.extract_text() or ""
            if not all(t in head for t in TABLE_WORDS):
                continue
            m = re.search(r"\d\.\s*(Remote|Field)\s+Maintenance", head, re.I)
            table = f"{m.group(1).title()} maintenance" if m else "Troubleshooting"
            cols = _columns(page)
            if not cols:
                continue
            used.add(i)
            for symptom, hit in _rows(page, cols).items():
                key = (table, symptom)
                if key not in found:
                    order.append(key)
                found[key].extend(c for c in hit if c not in found[key])
    chunks = []
    for table, symptom in order:
        causes = found[(table, symptom)]
        if not causes:
            continue
        lines = [f"{symptom}. Possible causes and how to test them (manual {table.lower()} table):"]
        alias = field_words(symptom)
        if alias:
            lines.insert(1, f"In field words: {alias}.")
        lines += [f"- {c['cause']}: {c['test'] or 'see manual'}" for c in causes]
        chunks.append((f"{table}: {symptom}", "\n".join(lines)))
    return chunks, used
