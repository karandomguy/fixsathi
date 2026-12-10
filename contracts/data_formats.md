# Data and eval formats

Owner of the files: Bodke (Data pack). Owner of this format: Karan. Feature B reads `data/`;
Feature G reads `eval/`.

## data/manual.pdf
A real, publicly available inverter split-AC service manual that covers an E5 /
outdoor-fan fault (or the brand's equivalent code). Note its source URL in
`data/SOURCES.md`.

## data/bulletin.md
One service bulletin, markdown. First line `# <title>`, then sections with `## <section>`.
Include the R32/R290 handling steps here. Mark it `(synthetic)` in the title.

## data/tickets.jsonl
One past repair ticket per line. All synthetic; say so in `data/SOURCES.md`.
```json
{"ticket_id": "T-118", "appliance": "1.5 ton inverter split AC", "brand": "Brand X", "error_code": "E5", "symptom": "Outdoor fan not running, unit trips after 2 min", "diagnosis": "Fan motor winding open", "fix": "Replaced outdoor fan motor FM-15I", "parts": ["FM-15I"], "first_visit_fix": true, "language_of_notes": "en"}
```

## db/seed/*.csv
`job_cards.csv`, `parts_stock.csv` with the columns of the tables in `contracts/schema.sql`.
Include job `4821` (E5, outdoor fan) and part `FM-15I` in stock somewhere.

## eval/questions.csv
```
qid,language,text,expected_source,expected_tool
q01,hi-IN,"1.5 ton inverter AC mein E5 aa raha hai, outdoor fan nahi chal raha",6.2 Error code E5,search_knowledge
```
- `language`: `hi-IN` (Hinglish), `ta-IN` (Tanglish), `en-IN`.
- `expected_source`: the manual `section` or the `ticket_id` that answers it.
- `expected_tool`: the first tool the agent should call.
- Target: 20 `hi-IN`, 10 `ta-IN`, 10 `en-IN`.

## eval/questions/<qid>_<noise>.wav
Mono, 16 kHz, 16-bit. `<noise>` is `clean`, `snr10` or `snr5`
(outdoor noise mixed in at about 10 dB and 5 dB SNR). Example: `q01_snr10.wav`.

## eval/results.csv (written by Feature G)
```
qid,language,noise,top3_hit,right_tool,first_audio_ms
```
