"""Load the mock seed data (db/seed/*.csv) into Postgres. Owner: Bodke.

    python db/seed_db.py            # reset the mock tables and load the seeds

It empties ONLY Bodke's mock tables (job_cards, parts_stock, parts_requests, test_results,
escalations, audit_log). Because sessions.job_id references job_cards, the agent's
`sessions` rows are emptied too (TRUNCATE ... CASCADE). Run it before a demo, not during one.
The schema itself comes from contracts/schema.sql (docker compose loads it on first start).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.actions.db import connect  # noqa: E402

SEED_DIR = ROOT / "db" / "seed"
MOCK_TABLES = ["audit_log", "escalations", "test_results", "parts_requests", "parts_stock", "job_cards"]


def _rows(name: str) -> list[dict]:
    with open(SEED_DIR / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def seed() -> dict:
    jobs, stock = _rows("job_cards.csv"), _rows("parts_stock.csv")
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"TRUNCATE {', '.join(MOCK_TABLES)} RESTART IDENTITY CASCADE")
        for j in jobs:
            cur.execute(
                """INSERT INTO job_cards (job_id, technician, customer_area, appliance, model, unit_type,
                                          refrigerant, brand, complaint, error_code, status)
                   VALUES (%(job_id)s, %(technician)s, %(customer_area)s, %(appliance)s, %(model)s,
                           %(unit_type)s, %(refrigerant)s, %(brand)s, %(complaint)s, %(error_code)s, %(status)s)""",
                j,
            )
        for s in stock:
            s = {**s, "technician": s["technician"] or None,
                 "distance_hint_km": float(s["distance_hint_km"]), "quantity": int(s["quantity"])}
            cur.execute(
                """INSERT INTO parts_stock (part_code, part_name, location_type, location, technician,
                                            area, distance_hint_km, quantity)
                   VALUES (%(part_code)s, %(part_name)s, %(location_type)s, %(location)s, %(technician)s,
                           %(area)s, %(distance_hint_km)s, %(quantity)s)""",
                s,
            )
    return {"job_cards": len(jobs), "parts_stock": len(stock)}


if __name__ == "__main__":
    print("Seeded:", seed())
