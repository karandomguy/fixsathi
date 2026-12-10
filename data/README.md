# Data pack

Owner: **Bodke**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

Formats: `contracts/data_formats.md`. The assistant can draft the synthetic parts; Bodke checks them.

```
Goal: data/manual.pdf (a real public inverter split-AC service manual with an E5 / outdoor fan fault; source URL in data/SOURCES.md), data/bulletin.md (synthetic, includes R32/R290 handling), ~30 synthetic tickets in data/tickets.jsonl, db/seed CSVs, eval/questions.csv with 40 questions (20 Hinglish, 10 Tanglish, 10 English) and their expected source and tool, and recordings eval/questions/<qid>_{clean,snr10,snr5}.wav.
Files you may edit: data/, db/seed/, eval/questions/, eval/questions.csv
Contract: contracts/data_formats.md
Done when: every row in questions.csv points to a real manual section or ticket, and each question has its 3 recordings. Share the first 5 tickets and 5 questions with Karan early.
Do not touch: backend/, frontend/
```
