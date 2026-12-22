# PROGRESS

## Plan
| # | Milestone | Key work | Check |
|---|-----------|----------|-------|
| 0 | Preflight | Env audit | Report sent |
| 1 | Database | compose.yaml (pgvector pg16), schema, idempotent seed, read-only role `kestrel_ro` | Seed twice -> same counts; RO user cannot write |
| 2 | RAG | docs/*.md, chunker, nomic-embed-text embeddings -> doc_chunks | Similarity query finds the 30-day rule |
| 3 | Backend | FastAPI: /chat /transcribe /health; 6 fixed tools; Ollama tool-calling + fallback router; last-N-turn memory | Unit tests for tools; real-model chat |
| 4 | Frontend | React+Vite chat, examples, mic, upload, transcript confirm, Source line | Build passes; browser check on localhost |
| 5 | Voice | faster-whisper small (base fallback), spoken test wav via Windows SAPI | Transcript matches |
| 6 | HubSpot (optional) | CSV fallback, labelled "local sample data". No HubSpot setup without owner OK | Contact lookup from CSV |
| 7 | Finish | start.ps1, .env.example, README, DEMO, final push | Fresh start with one command |

Design notes: tools compute all arithmetic in code; validated args; read-only DB user; Postgres on host port 5433 if 5432 is busy; Whisper runs in backend venv (PyAV bundled, no ffmpeg needed).

## Status
- **M0 Preflight:** done (see findings)
- **M1 Database:** done. Seed run twice -> identical counts (6/1/1). RO user: writes denied by privileges and by read-only session default (both verified).
- **M2 RAG:** docs + chunker + ingest code written. NOT run: needs Ollama (embeddings).
- **M3 Backend:** code written (/chat /transcribe /health, 6 tools, fallback router). Tools: 7/7 pytest pass against real DB. Router picks the right tool for all 6 acceptance questions. NOT tested against the real model (no Ollama). /chat returns a clear 503 when Ollama is down (verified).
- **M4 Frontend:** builds; checked in Chrome on localhost: renders, shows "Not ready - Ollama is not running", audio upload shows transcript in the input for confirmation before sending.
- **M5 Voice:** faster-whisper small, 2.0 s for a 2.5 s clip, transcript exactly "When are the hubs back in stock?" (spoken file made with Windows SAPI). Works via /transcribe and through the browser upload.
- **M6 HubSpot:** CSV fallback in place and labelled "local sample data" (tested). HubSpot code path exists but is untested; no HubSpot setup done.
- **M7 Finish:** start.ps1 / run.cmd / stop.ps1, .env.example, .gitignore, README, DEMO written. One command verified on a warm machine (9 s, health OK, browser opens). NOT verified: a first-ever run on a clean clone (venv + npm install path), and DEMO "Expect" lines against the real model.
- **Acceptance tests (6 x 3 runs): NOT RUN.** They need Ollama + llama3.1 (not installed). Nothing here is claimed as passed.
- Still to do once Ollama is available: pull models, run ingest, run the 6 acceptance tests x3 through the app, record results here, tune tool descriptions / router if needed.

Port note: another project's container (`ledgerlab-backend`) owns port 8000, so this backend uses **8010**.

## M0 findings (2026-12-22)
| Item | Result |
|------|--------|
| Git / remote | git 2.55; remote reachable and empty; stored GitHub credential present; push access confirmed on first push |
| Ollama | NOT installed (no binary, no ~/.ollama, nothing on 11434). Llama 3.1 is not on this machine in any form I could find |
| Docker | Docker Desktop installed, was stopped; started it, daemon OK, `pgvector/pgvector:pg16` pulled |
| Other containers | `ledgerlab-*` (3) auto-started with Docker Desktop. Not mine, left untouched |
| Node / Python | Node 24.20, npm 11.19, Python 3.12.10 (3.14 also present) |
| RAM | 15.4 GB total, **0.9 GB free** with Docker + ledgerlab running (WSL VM holds ~3 GB) |
| Disk | C: 125 GB free, D: 38 GB free (project is on D:) |
| GPU | Intel integrated only, so CPU inference; expect slow replies |
| Ports | 5432, 8000, 5173, 11434 all free |
| ffmpeg | not installed; not needed (faster-whisper decodes via PyAV) |
| Network | ollama.com, huggingface.co, pypi.org reachable |

## Blocked / needs owner
1. Install Ollama (system software). Per-user installer, no admin expected.
2. Llama 3.1 is not on this machine. Needs a pull (~4.9 GB for 8b). Not a paid/cloud API.
3. RAM headroom for the 8b model.
