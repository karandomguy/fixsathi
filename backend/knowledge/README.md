# B. Knowledge search

Owner: **Karan**. Only this owner's assistant edits this folder.

Read `/AGENTS.md` first. Paste the task card below into your AI assistant as the first task.

### Card B (est. 3 h)
```
Goal: scripts/ingest.py loads data/manual.pdf (keep the outdoor-fan troubleshooting flow as one chunk with its section name), data/bulletin.md and data/tickets.jsonl into `chunks` with multilingual Gemini embeddings (Vertex AI); backend/knowledge/search.py implements search_knowledge(query, top_k) returning {grounded, chunks} exactly as in contracts/tools.py, grounded = top score >= GROUNDED_THRESHOLD.
Files you may edit: backend/knowledge/, scripts/ingest.py, tests/knowledge/
Contract: contracts/tools.py (search_knowledge, GROUNDED_THRESHOLD), contracts/schema.sql (chunks), contracts/data_formats.md
Done when: python -m backend.knowledge.eval_text prints top-3 accuracy over eval/questions.csv (text only) and the score spread used to pick the threshold; a Hinglish "outdoor fan nahi chal raha" query returns the English troubleshooting section; an off-topic query returns grounded: false. If the best threshold is not 0.60, tell Karan to update the contract.
Do not touch: data/ (Bodke owns it), backend/agent/
```
