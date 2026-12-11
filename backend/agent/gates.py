"""Pure rules for card A2 (contracts/gates.md): reply classification, read-back sentences,
safety steps. No I/O here, so every rule is unit-tested on its own. Owner: Karan.
"""
from __future__ import annotations

import re
import unicodedata

# ------------------------------------------------------------------ 1. yes / no / unclear
YES_WORDS = {
    # Latin
    "haan", "han", "haa", "haanji", "yes", "yeah", "ok", "okay", "karo", "chalega",
    "aama", "aamam", "seri", "sari", "podu", "pannu",
    # Devanagari
    "हाँ", "हां", "हा", "हाँजी", "करो", "चलेगा",
    # Tamil
    "ஆமா", "ஆமாம்", "சரி", "போடு", "பண்ணு",
}
YES_PHRASES = {
    ("ha", "ji"), ("theek", "hai"), ("thik", "hai"), ("sahi", "hai"), ("kar", "do"),
    ("जी", "हाँ"), ("ठीक", "है"), ("सही", "है"), ("कर", "दो"),
}
NO_WORDS = {
    "nahi", "nahin", "nai", "na", "mat", "ruko", "no", "cancel", "venda", "vendam", "illa", "illai",
    "नहीं", "नही", "ना", "मत", "रुको",
    "வேண்டா", "வேண்டாம்", "இல்ல", "இல்லை",
}


def words(text: str) -> list[str]:
    """Lowercase, punctuation and symbols to spaces, then whole words.

    Combining marks (Devanagari matras, Tamil vowel signs) are kept: they are part of words.
    """
    text = unicodedata.normalize("NFC", text.lower())
    text = "".join(" " if unicodedata.category(ch)[0] in "PSZ" else ch for ch in text)
    return [w for w in re.split(r"\s+", text) if w]


# Fragments that only count as the whole reply ("na" alone is no; "...kar do na" is not).
SHORT_FRAGMENTS = {"हा", "ना"}


def is_fragment(w: str) -> bool:
    return w in SHORT_FRAGMENTS or (w.isascii() and len(w) <= 2)


def classify_reply(text: str) -> str:
    """'yes', 'no' or 'unclear'. No wins over yes. Short tokens count only as the whole reply."""
    ws = words(text)
    if not ws:
        return "unclear"
    alone = len(ws) == 1

    def counts(w: str) -> bool:
        return alone or not is_fragment(w)

    has_no = any(w in NO_WORDS and counts(w) for w in ws)
    pairs = set(zip(ws, ws[1:]))
    has_yes = any(w in YES_WORDS and counts(w) for w in ws) or bool(pairs & YES_PHRASES)
    if has_no:
        return "no"
    return "yes" if has_yes else "unclear"


# ------------------------------------------------------------------ 2. read-back sentences
def readback(tool: str, params: dict, lang: str = "hi-IN", part_name: str | None = None) -> str:
    """The sentence the agent says before a gated write. Plain, specific, ends with a yes/no ask."""
    job = params.get("job_id", "")
    if tool == "create_parts_request":
        q, src = params.get("quantity", 1), params.get("source_location", "")
        part = part_name or params.get("part_code", "")
        return {"en-IN": f"Raise a request for {q} x {part} from {src} on job {job}? Yes or no?",
                "ta-IN": f"Job {job}-ku {src}-la irundhu {q} {part} request podava? Aama illa?",
                }.get(lang, f"{src} se {q} {part} job {job} pe chadhaun? Haan ya nahi?")
    if tool == "update_job_card":
        d, s = params.get("diagnosis", ""), params.get("status", "")
        return {"en-IN": f"Update job {job}: {d}, status {s}? Yes or no?",
                "ta-IN": f"Job {job} update pannava: {d}, status {s}? Aama illa?",
                }.get(lang, f"Job {job} update karun: {d}, status {s}? Haan ya nahi?")
    if tool == "escalate_to_senior":
        return {"en-IN": f"Send job {job} to a senior engineer? Yes or no?",
                "ta-IN": f"Job {job} senior engineer-ku anuppava? Aama illa?",
                }.get(lang, f"Job {job} senior engineer ko bhejun? Haan ya nahi?")
    raise ValueError(f"{tool} is not a gated tool")


# ------------------------------------------------------------------ 3. safety steps
FLAMMABLE = {"R32", "R290"}

# A step that touches these is electrical or refrigerant work, whatever kind Gemini gave it.
ELECTRICAL_WORDS = ("capacitor", "capacitance", "wire", "wiring", "terminal", "pcb", "board", "contactor",
                    "relay", "winding", "motor", "compressor", "voltage", "volt", "current", "fuse",
                    "connector", "multimeter", "clamp meter", "कैपेसिटर", "तार", "वायर", "मोटर",
                    "கேபாசிட்டர்", "வயர்")
REFRIGERANT_WORDS = ("refrigerant", "gas", "leak", "braz", "weld", "pressure", "gauge", "charging",
                     "recharge", "vacuum", "flare", "r32", "r290", "r410", "r22", "गैस", "லீக்", "கேஸ்")


def effective_kind(kind: str, text: str) -> str:
    """Never weaker than what the words say: refrigerant > electrical > check."""
    t = text.lower()
    if kind == "refrigerant" or any(w in t for w in REFRIGERANT_WORDS):
        return "refrigerant"
    if kind == "electrical" or any(w in t for w in ELECTRICAL_WORDS):
        return "electrical"
    return kind


def safety_steps(kind: str, refrigerant: str, safety_sent: bool) -> list[str]:
    """Steps to read before a step, or [] when the rule does not fire.

    Fires on the first electrical/refrigerant step of the session and on every refrigerant step.
    """
    ref = (refrigerant or "").upper()
    if kind == "refrigerant":
        if ref in FLAMMABLE:
            return [f"{ref} is flammable: no flame or spark nearby", "Ventilate the area",
                    "Use an electronic leak detector, not a flame"]
        return ["Wear gloves and goggles", "Recover the refrigerant, never vent it", "Ventilate the area"]
    if kind == "electrical" and not safety_sent:
        steps = ["Switch off and isolate power", "Wait 3 minutes for capacitors to discharge"]
        if ref in FLAMMABLE:
            steps.append(f"{ref} is flammable: no flame or spark nearby")
        return steps
    return []
