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
- **M2 RAG:** docs + chunker + ingest code written. Run later, see the update below.
- **M3 Backend:** code written (/chat /transcribe /health, 6 tools, fallback router). Tools: 7/7 pytest pass against real DB. Router picks the right tool for all 6 acceptance questions. Since tested against the real model, see results below. /chat returns a clear 503 when Ollama is down (verified).
- **M4 Frontend:** builds; checked in Chrome on localhost: renders, shows "Not ready - Ollama is not running", audio upload shows transcript in the input for confirmation before sending.
- **M5 Voice:** faster-whisper small, 2.0 s for a 2.5 s clip, transcript exactly "When are the hubs back in stock?" (spoken file made with Windows SAPI). Works via /transcribe and through the browser upload.
- **M6 HubSpot:** CSV fallback in place and labelled "local sample data" (tested). HubSpot code path exists but is untested; no HubSpot setup done.
- **M7 Finish:** start.ps1 / run.cmd / stop.ps1, .env.example, .gitignore, README, DEMO written. One command verified on a warm machine (9 s, health OK, browser opens). Clean clone verified later, see the sanity check.
- **M2 RAG (update):** Ollama installed (0.40.25, per-user, owner approved), `nomic-embed-text` pulled, ingest run: 7 chunks / 2 files in doc_chunks.

## Model decision (owner)
Llama 3.1 was not on the machine and free RAM was ~1-2 GB. Owner told me to free memory or else use **Gemma 4 e2b**. I did not close Chrome (owner's browser) or the `ledgerlab-*` containers (CLAUDE.md: never stop other projects). Nothing closable freed enough, so the model is `gemma4:e2b` (4.6 GB pull). Thinking mode is turned off in the Ollama call (`think: false`) because it took ~30 s per reply. HubSpot: owner said ignore it; untouched.

## Acceptance results (real model gemma4:e2b, through the running app, 3 runs each)
Run with `scripts/acceptance.py 3` (voice test: spoken file made locally with Windows speech -> /transcribe -> /chat).

| # | Question | Expected | Run 1 | Run 2 | Run 3 | Result |
|---|---|---|---|---|---|---|
| 1 | What's below reorder level? | KS-CHG-002, KS-HUB-003, KS-KEY-005 only | PASS | PASS | PASS | 3/3 |
| 2 | Can we fulfil SO-1003? | no, 5 units short | PASS | PASS | PASS | 3/3 |
| 3 | Can a customer return a hub 45 days after delivery? | no, 30-day limit | PASS | PASS | PASS | 3/3 |
| 4 | VOICE: When are the hubs back in stock? | 100 units due 5 January 2027 | PASS | PASS | PASS | 3/3 |
| 5 | Who is our contact at Bluepeak Retail? | Dana Perera | PASS | PASS | PASS | 3/3 |
| 6 | How many webcams do we have? | says there is no such product | PASS | PASS | PASS | 3/3 |

All 18 answers were picked by the model itself (fallback router not needed). Pass criteria are regex checks on the answer text (see the script); I also read the answers.

### What failed on the way, and the fixes
- First full run: 15/18. Voice test 0/3: the model gave the date as 2027-01-05 and left out the 100 units. Fix: tools now return a code-written `summary` and only human dates.
- Test 3 passed loosely at first: the model paraphrased the question and dropped "45 days", so the code-side 30-day check did not fire and it just quoted the policy. Fix: `search_policies` always searches with the user's original wording. Check tightened to require "45".
- A "no such product" example in my prompt leaked into an unrelated answer. Fix: removed the example; not-found wording now comes from the tools.

## Pre-push sanity check (2026-12-22)
Off-script questions found defects the six scripted tests missed. All fixed, and added to `scripts/acceptance.py` as X1-X5:

| # | Question | Before | Now |
|---|---|---|---|
| X1 | Return an opened headset after 10 days? | **Wrong: "Yes"** | No, must be unused (3/3) |
| X2 | Return an unused, boxed mouse with invoice after 10 days? | not tested | Yes (3/3) |
| X3 | Follow-up "What about 20 days?" | generic help reply | Yes, if the conditions are met (3/3) |
| X4 | When is PO-2001 due? | "could not find any information" | 5 January 2027 (3/3) |
| X5 | Hubs in stock? -> When are they back? | worked | 100 units, 5 January 2027 (3/3) |

- X1 was caused by an earlier fix here (policy text was no longer passed to the model once the day count was computed).
- "Not found" replies now use the tool's own sentence, because the model's wording drifted and test 6 failed 0/3 in one run.
- `FRONTEND_PORT` in `.env` was ignored; fixed.
- Result: spec tests 18/18, extra tests 15/15, unit tests 10/10.
- **Clean clone:** `run.cmd` on a fresh clone, with its own database and ports, took 106 s and passed all 11 questions once. Docker image, Ollama models and the Whisper model were already on this machine, so a new machine will take longer.

## Small talk (owner request, 2026-12-22)
"Hello", "How're you doing?" and "Who do you represent?" all got the same fixed help message, because any message without a lookup had the model's reply thrown away. Now greetings, thanks, goodbyes and "who are you" questions are answered by the model, using a separate prompt.

- A message counts as small talk only if nothing is left once the greeting words are removed, so "Hi, can we fulfil SO-1003?" still does the lookup.
- Small-talk replies get no chat history, and any reply containing a figure is dropped.
- Everything else without a lookup (for example "What is the capital of France?") still gets the fixed help message.
- First attempt put the instruction in the main prompt: it made "Thanks!" reply oddly and leaked into business answers, so it was split out.
- Tests: unit 37/37; acceptance 51/51 (6 spec + 11 extra questions, 3 rounds, X6-X11 are new); checked in Chrome.

## Known weak spots
- "Which products are NOT low on stock?" lists the low ones: there is no tool for the opposite question.
- Small model: other unusual phrasings may still go wrong. Stick to DEMO.md for the meeting.

## Not verified
- The real microphone (audio upload was tested in Chrome; recording was not).
- HubSpot (ignored at the owner's request).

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
- 2026-12-22: `git push` to main refused by GitHub (403, "Write access to repository not granted"). Reading still works and earlier pushes the same day succeeded. The small-talk change is committed locally until write access is restored.

Otherwise nothing. (Ollama was installed and Gemma 4 e2b chosen; see Model decision.)
