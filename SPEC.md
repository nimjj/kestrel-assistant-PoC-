# Kestrel Assistant: chatbot POC

## Goal
A local chatbot a manager can try in 5 minutes. Kestrel Supply Co. is a fictional distributor of computer accessories. Staff ask about stock, orders, policies and customer contacts, by text or voice.

## Repo setup
- Remote: https://github.com/Adept-Technologies-Partners/Adept-Tech-Chatbot (expected to be empty), branch main.
- This folder already holds CLAUDE.md and SPEC.md, so use `git init -b main` and add the remote.
- Run `git ls-remote` first. If the remote already has commits, stop and ask.

## Stack
- frontend/: React + Vite
- backend/: Python FastAPI
- LLM: Llama 3.1 already on this machine. Check `ollama list` and use that tag. If it isn't served by Ollama, tell me what you found before changing anything.
- Embeddings: nomic-embed-text on Ollama
- Database: Postgres with pgvector, one Docker Compose service
- Voice: faster-whisper, "small" model (use "base" if too slow)

## Milestones
### 0. Preflight
Check git push access, Ollama and the model, Docker running, Node, Python, free RAM and disk, ports. Report all problems in one message.

### 1. Database
Tables: products (sku, name, stock, reorder_level, unit_price_usd), sales_orders (order_no, customer, sku, qty, status), purchase_orders (po_no, sku, qty, due_date), doc_chunks (source, content, embedding).
The seed script must be safe to run twice. The app connects with a read-only database user.

Products (sku, name, stock, reorder level, USD):
- KS-CAB-001, USB-C Cable 1m, 420, 100, 4.50
- KS-CHG-002, 65W GaN Charger, 35, 50, 22.00
- KS-HUB-003, 7-in-1 USB-C Hub, 0, 30, 31.00
- KS-MOU-004, Wireless Mouse, 210, 80, 9.75
- KS-KEY-005, Mechanical Keyboard, 18, 25, 38.00
- KS-HDS-006, USB Headset, 95, 40, 17.50

Orders:
- SO-1003: Bluepeak Retail, 40 x KS-CHG-002, pending
- PO-2001: 100 x KS-HUB-003, due 2027-01-05

### 2. Documents (RAG)
Write docs/returns.md (returns accepted within 30 days of delivery, unused, with proof of purchase) and docs/discounts.md (5% off for 100+ units of one SKU). Chunk, embed, store in doc_chunks.

### 3. Backend and tools
Endpoints: POST /chat, POST /transcribe, GET /health.
The model picks from fixed, parameterised, read-only functions. No free-form SQL:
- get_product(sku_or_name)
- list_low_stock()  (stock below reorder level)
- check_order(order_no)  (returns available, required and shortfall)
- incoming_stock(sku_or_name)
- search_policies(question)
- find_contact(company)
All arithmetic happens in code. If there is no data, the answer says so. Validate tool arguments; if Llama 3.1 picks tools unreliably, improve descriptions first, then add a simple fallback router. Keep the last few turns as context.

### 4. Frontend
One clean chat screen: message list, input, loading state, mic button, audio upload, 5 example question buttons, and under each answer a "Source" line naming the tool or document used. Show the transcript before sending it. Readable on a laptop screen at a meeting.

### 5. Voice
faster-whisper behind /transcribe. Test it without me by generating a spoken audio file locally.

### 6. HubSpot (optional)
Read-only contact lookup using a HubSpot Service Key (scope crm.objects.contacts.read, plus companies read if needed) in .env as HUBSPOT_SERVICE_KEY. Create hubspot_import.csv with Dana Perera, dana@bluepeak.example, Bluepeak Retail (fictional).
Without a key, find_contact reads that CSV and the Source line says "local sample data". Never label it HubSpot.
Ask me before doing any HubSpot setup.

### 7. Finish
- start script for this OS: one command starts database, backend and frontend
- .env.example, .gitignore
- README.md: setup, start command, how it works (short), limits
- DEMO.md: 5-minute script, starting with question 2
- Final push to main

## Acceptance tests
Run against the real model, through the running app, each 3 times. Record results in PROGRESS.md.
1. "What's below reorder level?" -> KS-CHG-002, KS-HUB-003, KS-KEY-005 only
2. "Can we fulfil SO-1003?" -> no, 5 units short
3. "Can a customer return a hub 45 days after delivery?" -> no, 30-day limit
4. Voice: "When are the hubs back in stock?" -> 100 units due 5 January 2027
5. "Who is our contact at Bluepeak Retail?" -> Dana Perera
6. "How many webcams do we have?" -> says there is no such product

## Done means
All tests pass 3 out of 3 (or failures are written down honestly), a fresh start with the one command works, and main is pushed with no secrets.
