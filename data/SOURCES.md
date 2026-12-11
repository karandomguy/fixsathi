# Data sources

## Service manual (REAL, public) — STATUS: picked and checked (11 Dec 2026)

**Midea XTREME ONOFF series service manual** (R32, on/off = fixed speed), code
`SM_AG_R32_ONOFF_TH_NA_2007`, 162 pages, 52 MB, from midea.com (Thailand site).

```bash
curl -L -o data/manual.pdf "https://www.midea.com/content/dam/midea-aem/th/air-conditioners/residential-air-conditioner/fixed-speed-ac/msagb-09crn8-pc6/SM_AG_R32_ONOFF_TH_NA_H_200716_2-H5134.pdf"
# sha256 1b05272ab09a3b0187148bff87808b32fdb00fb55798cb98b29f613cfcc55292
```
`data/manual.pdf` is git-ignored (52 MB is too big for the repo); everyone downloads it with
the command above. PDF page numbers below are the file's pages; the manual's own printed
page numbers ("Troubleshooting 13") are in brackets.

| Fact | Value (from the manual) |
| --- | --- |
| Models covered | MSAGB-09CRN8 (9k), MSAGB-12CRN8 (12k), **MSAGC-18CRN8 / MOX330-18CN8 (18k Btu/h = 1.5 ton)**, MSAGD-24CRN8 (24k); 220 V 50 Hz 1-phase (p.13) |
| Unit type | Fixed speed (on/off). Outdoor fan is an AC motor with a **run capacitor** ("Capacitor of fan motor", outdoor disassembly p.100-101) |
| Refrigerant | R32; full "Information servicing (For flammable materials)" section (p.7-12) |
| Error code for this fault | **None for the demo.** `EC 07` "outdoor fan speed outside the normal range" exists only "for some models" (p.125); the demo uses no code. |
| Troubleshooting section for "outdoor fan does not run" | Troubleshooting **5.2 Field maintenance** table (p.135, [Troubleshooting 13]): row **"Condenser (Outdoor) fan will not start"**. The stars in that row (checked against the rendered page) mark 5 causes: "Shorted or broken wires" -> "Test circuits with tester", "Faulty thermostat / room temperature sensor" -> "Test continuity of thermostat / sensor & wiring", **"Shorted or open capacitor" -> "Check capacitor with tester"**, "Faulty magnetic contactor for fan" -> "Test continuity of coil & contacts", "Shorted or grounded fan motor" -> "Check resistance with multimeter". (Loose connections and low voltage are NOT marked for this row.) The ingest builds one chunk per row from these stars (backend/knowledge/fault_tables.py). |
| Test order the demo follows | 1. Safety: power off, discharge capacitors (Troubleshooting 1 Safety Caution, p.124). 2. Rotate the fan by hand (does it turn easily?) (7.4, p.142). 3. **Check fan capacitor with tester** (p.135). 4. Fan motor winding resistance (8.2 Fan Motor Check, p.150). 5. Supply / contactor / connections. The manual's table lists causes, not a strict order; this order is cheapest-and-safest first, as in `data/bulletin.md`. |
| Fan capacitor rating (uF) | **Not printed in the manual text.** It is on the capacitor's own label (and possibly the wiring-diagram image). Demo keeps **2.5 uF** as the rated value, said as "rated value on the label". |
| Fan motor winding resistance | Table in 8.2 Fan Motor Check (p.150), by motor model: Black-Red main 68-450 ohm, Blue-Black aux 53-470 ohm. The manual does not say which motor the 18k unit uses. |
| R32 safety sections | "2. Information servicing (For flammable materials)": 2.5 Presence of fire extinguisher, 2.6 No ignition sources, 2.7 Ventilated area, 2.13 Detection of flammable refrigerants, 2.14 Leak detection methods, 2.15 Removal and evacuation, 2.16 Charging procedures (p.8-10) |

**For Karan (fixture + ingest):**
- The fixture's story (fixed speed, R32, no error code, capacitor first, 2.5 uF placeholder) fits this manual. Change the fixture's source line to cite "Field maintenance: Condenser (Outdoor) fan will not start" instead of "Troubleshooting: outdoor fan does not run".
- The rated 2.5 uF is not in the manual. Say "rated on the label" in the step text, or the agent may claim the manual says 2.5 uF.
- The fixture's winding value (115 ohm) and the tickets' values are made up; the manual's range is 68-470 ohm depending on motor.
- Ingest: keep the 5.2 Field maintenance tables (p.134-136) as one chunk, with the row "Condenser (Outdoor) fan will not start" in its section name, so the eval's `expected_source` strings match (the eval matches if either string contains the other).
- There is no water-leak troubleshooting in this manual; water-leak questions point to ticket T-122.

## Synthetic data (written by us, labelled synthetic)
- `data/bulletin.md`: one service bulletin, SB-2026-07 (synthetic).
- `data/tickets.jsonl`: 30 past repair tickets T-101 .. T-130 (synthetic). Outdoor-fan tickets:
  9 capacitor (T-101..T-108, T-118), 3 motor (T-109..T-111), 3 supply/contactor/PCB (T-112..T-114).
- `db/seed/*.csv`: mock job cards and stock (job 4821, van "Ravi" with 2 x CAP-2.5).
- `eval/questions.csv`: 40 questions (20 Hinglish, 10 Tanglish, 10 English) written by us.
  `expected_source` lists every acceptable answer, separated by `|` (manual section names, bulletin
  sections or ticket ids), as a company's senior engineers would grade; empty for tool-only
  questions (stock check, escalation), which are scored on the tool only.
  Tanglish rows must be checked and recorded by a native Tamil speaker.
