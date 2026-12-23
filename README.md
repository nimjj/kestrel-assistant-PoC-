# Kestrel Assistant (chatbot POC)

A local chatbot for a fictional distributor, Kestrel Supply Co. Staff ask about stock, orders, policies and customer contacts, by text or voice. Everything runs on this machine: no cloud LLM, no cloud speech.

## Setup (Windows)
You need these installed once:
- Docker Desktop (runs the Postgres + pgvector database)
- Ollama, with two models: `ollama pull gemma4:e2b` (about 4.6 GB on disk) and `ollama pull nomic-embed-text`. The model name is `LLM_MODEL` in `.env`; the owner chose Gemma 4 e2b over Llama 3.1 8B because this laptop has little free RAM.
- Node 20+ and Python 3.10+ (3.12 tested)

## Start
```powershell
.\start.ps1          # or: .\run.cmd  (bypasses PowerShell script policy)
```
One command: creates `.env` with random passwords (first run), starts the database, seeds it, indexes the policy documents, starts the backend (port 8010) and frontend (port 5173), and opens http://localhost:5173. The first run also builds the Python environment and installs frontend packages, which takes a few minutes. Stop with `.\stop.ps1` (add `-Db` to stop the database too). Logs are in `.logs\`.

If Ollama isn't running, the app still starts and shows "Not ready"; start Ollama and refresh.

## How it works
- **Tools, not free SQL.** The model can only choose from six fixed, read-only functions: `get_product`, `list_low_stock`, `check_order`, `incoming_stock`, `search_policies`, `find_contact`. Arguments are validated; unknown tools or bad arguments are rejected.
- **Code does the maths.** Shortfalls, reorder comparisons and "45 days vs a 30-day limit" are computed in Python. The model only words the result.
- **No data, no answer.** When a tool finds nothing, the reply says so. If the model fails to pick a tool, a keyword router picks one.
- **Ordinary conversation.** If no lookup fits, the model just talks (general questions, small talk). For company facts it has no data on, such as location or headcount, it is told to say so, and code drops any company figure that is not already in the conversation.
- **Policies** (`docs/*.md`) are split into sections, embedded with `nomic-embed-text`, stored in pgvector and searched by similarity.
- **Database access** uses a read-only Postgres user (privileges and a read-only session default).
- **Voice**: the mic or an uploaded file goes to `/transcribe` (faster-whisper "small", on CPU). The transcript appears in the input box so you can check it before sending.
- **Source line** under each answer names the tool or document used. Contacts say "local sample data" unless a HubSpot key is configured.

Layout: `backend/` FastAPI, `frontend/` React + Vite, `db/` schema, `docs/` policies, `compose.yaml` database, `hubspot_import.csv` sample contact.
- **Topic limits.** Medical, legal, financial and political advice, and writing code, are politely declined. Clear cases are caught in `backend/app/limits.py`; the rest is an instruction to the model, so it is not guaranteed.

## Limits
- General-knowledge answers come from the small model's memory and can be wrong. Their Source line says "no data source used".
- CPU only: replies took about 3 to 20 seconds in testing on this laptop (the first one after a restart is slowest). Free RAM was very low during testing (under 1 GB), so close other apps before a demo.
- A small model's wording varies between runs. Facts come from the tools (each returns a code-written summary the model rephrases), but the phrasing is the model's. Gemma 4 e2b is documented as weaker at tool calling than larger models, so unusual phrasings may fall back to the keyword router or get the "here is what I can help with" reply.
- Data is a tiny fictional seed (6 products, 1 sales order, 1 purchase order, 2 policies, 1 contact).
- Questions outside stock, orders, policy and contacts get a "here is what I can help with" reply.
- Single user, no login, English only, Windows start script only.
- HubSpot lookup (`HUBSPOT_SERVICE_KEY` in `.env`) is implemented but has not been tested against a real HubSpot account.
- Port 8000 is often used by other local projects, so the backend uses 8010 (set `BACKEND_PORT` in `.env`).

## Tests
Acceptance (needs the app running and Ollama; real model, through the app):
```powershell
backend\.venv\Scripts\python scripts\acceptance.py 3
```

Unit tests:
```powershell
cd backend
.venv\Scripts\python -m pytest tests -q     # tools, against the seeded database
```
