# B. Knowledge search

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

```
Goal: scripts/ingest.py loads data/manual.pdf, data/bulletin.md and data/tickets.jsonl into the `chunks` table with multilingual Gemini embeddings (Vertex AI); backend/knowledge/search.py implements search_knowledge(query, top_k) with the exact return shape in contracts/tools.py.
Files you may edit: backend/knowledge/, scripts/ingest.py, tests/knowledge/
Contract: contracts/tools.py (search_knowledge), contracts/schema.sql (chunks), contracts/data_formats.md
Done when: python -m backend.knowledge.eval_text prints top-3 accuracy over eval/questions.csv (text only), and a Hinglish query returns an English manual section.
Do not touch: data/ (Bodke owns it), backend/agent/
```
