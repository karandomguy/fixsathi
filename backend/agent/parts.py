"""Map the part Gemini names to a real part code (card A2). Owner: Karan.

Gemini does not know our part codes and guesses ("CAP-2.5UF" for CAP-2.5); the third real run
reported a stocked capacitor as out of stock because of that. The agent now (1) tells Gemini the
catalogue at session start and (2) maps a near-miss code or a part name to the real code.
"""
from __future__ import annotations

import re

Catalogue = dict[str, str]      # part_code -> part_name


def _tokens(s: str) -> set[str]:
    s = s.lower().replace("µ", "u")
    s = re.sub(r"(\d)\s*(uf|mfd|microfarad|micro farad)\b", r"\1 uf", s)
    return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", s))


def _numbers(s: str) -> set[str]:
    return {t for t in _tokens(s) if t[0].isdigit()}


def resolve_part_code(asked: str, catalogue: Catalogue) -> str | None:
    """The catalogue code `asked` means, or None if it is not clear.

    Exact code (any case) wins. Otherwise the numbers in the request must match the part's
    numbers exactly (2.5 must not become 35), and the best word overlap must be unique.
    """
    if not asked or not catalogue:
        return None
    by_upper = {c.upper(): c for c in catalogue}
    if asked.strip().upper() in by_upper:
        return by_upper[asked.strip().upper()]
    want, nums = _tokens(asked), _numbers(asked)
    best, best_score, tie = None, 0, False
    for code, name in catalogue.items():
        have = _tokens(code) | _tokens(name)
        if nums and not nums <= _numbers(code + " " + name):
            continue
        score = len(want & have)
        if score > best_score:
            best, best_score, tie = code, score, False
        elif score == best_score and score:
            tie = True
    return None if tie or best_score == 0 else best


def catalogue_line(catalogue: Catalogue) -> str:
    if not catalogue:
        return ""
    items = "; ".join(f"{c} = {n}" for c, n in sorted(catalogue.items()))
    return f"Part codes (use exactly these in check_part_stock and create_parts_request): {items}."
