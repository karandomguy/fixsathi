# Data pack

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

Formats and the "pick the manual first" rule: `contracts/data_formats.md`. The assistant can draft the synthetic parts; Bodke checks them.

### Card DATA (est. 4 h)
```
Goal: FIRST pick a real public split-AC service manual whose troubleshooting covers "outdoor fan does not run" with a capacitor check; write its URL, unit type, error code (if any), capacitor rating and test order in data/SOURCES.md and tell Karan (he aligns the demo fixture). Then: data/manual.pdf, data/bulletin.md (synthetic, includes R32/R290 handling), ~30 synthetic tickets in data/tickets.jsonl with tests_done and root_cause (outdoor-fan tickets: mostly capacitor, some motor, some supply/PCB), db/seed CSVs, eval/questions.csv with 40 questions (20 Hinglish, 10 Tanglish, 10 English) and expected source and tool, and recordings eval/questions/<qid>_{clean,snr10,snr5}.wav (record clean; mix noise by script). Tanglish recorded by a native Tamil speaker.
Files you may edit: data/, db/seed/, eval/questions/, eval/questions.csv
Contract: contracts/data_formats.md
Done when: data/SOURCES.md names the manual and its capacitor test; every row in questions.csv points to a real section or ticket; each question has its 3 recordings. Share the first 5 tickets and 5 questions with Karan early.
Do not touch: backend/, frontend/
```
