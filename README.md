# Kestrel Assistant (chatbot POC)

A local chatbot for a fictional distributor, Kestrel Supply Co. Staff ask about stock, orders, policies and customer contacts, by text or voice. Everything runs on this machine: no cloud LLM, no cloud speech.

## Setup (Windows)
You need these installed once:
- Docker Desktop (runs the Postgres + pgvector database)
- Ollama, with two models: `ollama pull llama3.1:8b` and `ollama pull nomic-embed-text`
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
- **Policies** (`docs/*.md`) are split into sections, embedded with `nomic-embed-text`, stored in pgvector and searched by similarity.
- **Database access** uses a read-only Postgres user (privileges and a read-only session default).
- **Voice**: the mic or an uploaded file goes to `/transcribe` (faster-whisper "small", on CPU). The transcript appears in the input box so you can check it before sending.
- **Source line** under each answer names the tool or document used. Contacts say "local sample data" unless a HubSpot key is configured.

Layout: `backend/` FastAPI, `frontend/` React + Vite, `db/` schema, `docs/` policies, `compose.yaml` database, `hubspot_import.csv` sample contact.

## Limits
- CPU only: replies from the 8B model can take from several seconds to a minute or more, depending on the laptop and free RAM (it needs about 5 to 6 GB).
- Small-model wording can vary between runs. Facts come from the tools, but the phrasing is the model's.
- Data is a tiny fictional seed (6 products, 1 sales order, 1 purchase order, 2 policies, 1 contact).
- Questions outside stock, orders, policy and contacts get a "here is what I can help with" reply.
- Single user, no login, English only, Windows start script only.
- HubSpot lookup (`HUBSPOT_SERVICE_KEY` in `.env`) is implemented but has not been tested against a real HubSpot account.
- Port 8000 is often used by other local projects, so the backend uses 8010 (set `BACKEND_PORT` in `.env`).

## Tests
```powershell
cd backend
.venv\Scripts\python -m pytest tests -q     # tools, against the seeded database
```
