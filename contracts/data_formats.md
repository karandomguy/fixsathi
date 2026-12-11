# Data and eval formats (v2)

Owner of the files: Bodke (Data pack). Owner of this format: Karan. Feature B reads `data/`;
Feature G reads `eval/`.

## Pick the manual FIRST; the demo follows it
The demo scenario must match a real troubleshooting flow in the manual we use. Before
writing tickets or seeds:
1. Find a real, public split-AC service manual whose troubleshooting covers "outdoor fan
   does not run" with a **capacitor check** (typical of fixed-speed units; most inverter units
   use a DC fan motor driven by the PCB, with no run capacitor).
2. Note the exact unit type, error code (if the manual has one for this), capacitor rating
   and test order. Put the manual's URL and these facts in `data/SOURCES.md`.
3. Tell Karan; he updates `contracts/fixtures/demo_events.json` and the seeds to match.
   The fixture today uses a fixed-speed R32 unit with no error code and a 2.5 uF capacitor
   as placeholders.

## data/manual.pdf
The real public manual above.

## data/bulletin.md
One service bulletin, markdown, `(synthetic)` in the title. First line `# <title>`, then
`## <section>`. Include the R32/R290 handling steps.

## data/tickets.jsonl
One past repair ticket per line, all synthetic (say so in `data/SOURCES.md`). Include several
"outdoor fan not running" tickets with different root causes: capacitor (most), motor
winding, supply/PCB.
```json
{"ticket_id": "T-118", "appliance": "1.5 ton split AC", "unit_type": "fixed_speed", "brand": "Brand X", "error_code": "", "symptom": "Outdoor fan not running, compressor running, not cooling", "tests_done": [{"test": "fan_capacitor", "value": 0.4, "unit": "uF", "rated_value": 2.5, "verdict": "FAIL"}, {"test": "fan_motor_winding", "value": 120, "unit": "ohm", "rated_value": 115, "verdict": "PASS"}], "root_cause": "Fan capacitor failed", "fix": "Replaced 2.5 uF fan capacitor", "parts": ["CAP-2.5"], "first_visit_fix": true}
```

## db/seed/*.csv
`job_cards.csv`, `parts_stock.csv` with the columns of `contracts/schema.sql`.
- Job `4821`: 1.5 ton split, fixed_speed, R32, complaint "Not cooling; outdoor fan not running".
- Van "Ravi": 2 x `CAP-2.5` (2.5 uF fan capacitor).
- 3 warehouses: capacitors and fan motors (`FM-15`).

## eval/questions.csv
```
qid,language,text,expected_source,expected_tool
q01,hi-IN,"1.5 ton AC ka outdoor fan nahi chal raha, compressor chal raha hai",Troubleshooting: outdoor fan does not run,search_knowledge
```
- `language`: `hi-IN` (Hinglish), `ta-IN` (Tanglish), `en-IN`. Target 20 / 10 / 10.
- Tanglish recorded by a native Tamil speaker.
- `expected_source`: every acceptable answer, `|`-separated: manual `section` names, bulletin
  sections or `ticket_id`s (a match is either name containing the other, ignoring case). Empty for
  tool-only questions (a stock check, an escalation request): those are scored on the tool only.
- `expected_tool`: the first tool the agent should call.

## eval/questions/<qid>_<noise>.wav
Mono, 16 kHz, 16-bit. `<noise>`: `clean`, `snr10`, `snr5` (outdoor noise mixed in by script
at about 10 dB and 5 dB SNR). Record clean once; mix the other two in code.

## eval/results.csv (written by Feature G)
```
qid,language,noise,top3_hit,right_tool,first_audio_ms
```
