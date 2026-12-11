"""Text-only retrieval eval (card B done-check). Owner: Karan.

    python -m backend.knowledge.eval_text

For every row of eval/questions.csv: is the expected section (or ticket id) in the top 3?
Prints accuracy by language, then the score spread that sets GROUNDED_THRESHOLD: the top
score of questions the data answers vs. off-topic questions it cannot answer.
"""
from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

from contracts.tools import GROUNDED_THRESHOLD
from backend.knowledge.search import search_knowledge

ROOT = Path(__file__).resolve().parents[2]

OFF_TOPIC = [
    "Washing machine drum not spinning, kya karun?",
    "Fridge ka light nahi jal raha",
    "Car AC compressor clutch not engaging",
    "Mobile phone screen crack ho gaya",
    "Geyser se paani garam nahi ho raha",
    "Laptop battery charge nahi ho rahi",
    "Inverter battery water level kaise check kare",
    "Ceiling fan bahut awaaz kar raha hai",
]


def hit(expected: str, chunks: list[dict]) -> bool:
    """Same rule as the voice eval (eval/runner/run.py): one of the '|'-separated acceptable answers
    and a returned section contain each other."""
    answers = [a.strip().lower() for a in expected.split("|") if a.strip()]
    return any(a in c["section"].lower() or c["section"].lower() in a for a in answers for c in chunks)


def suggest_threshold(answerable: list[float], off_topic: list[float]) -> float:
    """Midpoint between the weakest answerable scores and the strongest off-topic scores."""
    lo = sorted(answerable)[max(0, len(answerable) // 10)] if answerable else 1.0   # 10th percentile
    hi = max(off_topic) if off_topic else 0.0
    return round((lo + hi) / 2, 2)


def main(path: Path = ROOT / "eval" / "questions.csv") -> None:
    load_dotenv(ROOT / ".env")
    if not path.exists():
        sys.exit(f"{path} not found (Data pack task)")
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    by_lang: dict[str, list[bool]] = defaultdict(list)
    answerable = []
    misses = []
    tool_only = [r for r in rows if not r["expected_source"].strip()]
    rows = [r for r in rows if r["expected_source"].strip()]
    for r in rows:
        res = search_knowledge(r["text"], top_k=3)
        ok = hit(r["expected_source"], res["chunks"])
        by_lang[r["language"]].append(ok)
        if res["chunks"]:
            answerable.append(res["chunks"][0]["score"])
        if not ok:
            misses.append((r["qid"], r["expected_source"], [c["section"] for c in res["chunks"]]))
    off = [search_knowledge(q, top_k=1)["chunks"][0]["score"] for q in OFF_TOPIC]

    total = [x for v in by_lang.values() for x in v]
    print("Top-3 retrieval accuracy (text only)")
    print(f"{'language':10} {'questions':>9} {'top-3 hit':>10}")
    for lang, v in sorted(by_lang.items()):
        print(f"{lang:10} {len(v):9d} {100 * sum(v) / len(v):9.0f}%")
    print(f"{'all':10} {len(total):9d} {100 * sum(total) / max(1, len(total)):9.0f}%")
    if tool_only:
        print(f"(not counted: {len(tool_only)} tool-only questions {[r['qid'] for r in tool_only]}; "
              "no document is the answer, the voice eval checks their tool)")
    print("\nTop score spread")
    q = sorted(answerable)
    print(f"  answerable questions: min {q[0]:.2f}  10th pct {q[len(q) // 10]:.2f}  "
          f"median {statistics.median(q):.2f}")
    print("  answerable top scores: " + " ".join(f"{x:.2f}" for x in q))
    print("  off-topic top scores:  " + " ".join(f"{x:.2f}" for x in sorted(off)))
    print(f"  off-topic questions:  max {max(off):.2f}  median {statistics.median(off):.2f}")
    s = suggest_threshold(answerable, off)
    print(f"  current GROUNDED_THRESHOLD {GROUNDED_THRESHOLD:.2f}, suggested {s:.2f}"
          + ("" if abs(s - GROUNDED_THRESHOLD) < 0.03 else "  -> tell Karan to update contracts/tools.py"))
    if misses:
        print("\nMisses (qid, expected, got):")
        for m in misses:
            print(f"  {m[0]}: {m[1]!r} -> {m[2]}")


if __name__ == "__main__":
    main()
