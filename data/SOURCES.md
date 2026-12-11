# Data sources

## Service manual (REAL, public) — STATUS: candidate, not confirmed yet

Rule (contracts/data_formats.md): a real public **fixed-speed** split-AC service manual whose
troubleshooting covers "outdoor fan does not run" with a **capacitor check**. The demo story
follows this manual, so Karan aligns `contracts/fixtures/demo_events.json` to it.

**Candidate:** Midea XTREME ONOFF series, R32, on/off (fixed-speed) split AC, service manual
`SM_AG_R32_ONOFF_TH_NA_H_200716_2-H5134.pdf`, from midea.com (Thailand site):
https://www.midea.com/content/dam/midea-aem/th/air-conditioners/residential-air-conditioner/fixed-speed-ac/msagb-09crn8-pc6/SM_AG_R32_ONOFF_TH_NA_H_200716_2-H5134.pdf

Still to confirm by opening the PDF (fill in, then tell Karan):

| Fact | Value |
| --- | --- |
| Models covered | TODO |
| Unit type | fixed speed (on/off) — confirm |
| Refrigerant | R32 — confirm |
| Error/protection code for outdoor fan fault (if any) | TODO |
| Outdoor fan capacitor rating (uF / V) for the 1.5 ton (18k BTU) model | TODO |
| Fan motor winding resistance (ohm) | TODO |
| Troubleshooting section name + page for "outdoor fan does not run" | TODO |
| Test order in that section | TODO |
| R32 safety section name + page | TODO |

If this manual has no capacitor check in its outdoor-fan troubleshooting, pick another
fixed-speed R32 manual (search: "on/off split air conditioner R32 service manual pdf").

After confirming: copy it to `data/manual.pdf` and replace the placeholder section names in
`eval/questions.csv` (the rows whose expected_source starts with "Troubleshooting:",
"Safety:" or "Maintenance:") with the manual's exact section titles.

## Synthetic data (written by us, labelled synthetic)
- `data/bulletin.md`: one service bulletin, SB-2026-07 (synthetic).
- `data/tickets.jsonl`: 30 past repair tickets T-101 .. T-130 (synthetic). Outdoor-fan tickets:
  8 capacitor (T-101..T-108, T-118), 3 motor (T-109..T-111), 3 supply/contactor/PCB (T-112..T-114).
- `db/seed/*.csv`: mock job cards and stock (job 4821, van "Ravi" with 2 x CAP-2.5).
- `eval/questions.csv`: 40 questions (20 Hinglish, 10 Tanglish, 10 English) written by us.
  Tanglish rows must be checked and recorded by a native Tamil speaker.
