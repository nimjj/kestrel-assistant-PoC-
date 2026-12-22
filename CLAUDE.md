# Working rules (read first, every session)

Build the project described in SPEC.md. The owner is away and follows along on a phone through Remote Control.

## How to work
- Work through SPEC.md milestones in order without waiting for "continue".
- After each milestone: run its checks, update PROGRESS.md (done / next / blocked), commit, push.
- If something is blocked, log it in PROGRESS.md, ask once in one short message, and carry on with everything that doesn't depend on it.
- Keep messages short enough to read on a phone.
- Never report a test as passed unless you ran it and saw it pass.

## Allowed without asking
- Create and edit files inside this project folder.
- Install project dependencies (npm packages, Python packages in a .venv here).
- Run the app, tests, git, and this project's own Docker Compose service.
- Pull the embedding model in Ollama and download the Whisper model.
- Use Chrome to open and test the app on localhost and to read public documentation.
- Commit and push to the main branch of https://github.com/Adept-Technologies-Partners/Adept-Tech-Chatbot

## Ask me first (I will answer from my phone)
- Installing system software, or anything needing admin rights.
- Any sign-in, account creation, terms acceptance or new API key.
- Anything in HubSpot. First confirm with me that it is a test account, not Adept's real one.
- Deleting anything you did not create in this project.

## Never
- Force-push or rewrite git history.
- Commit .env, keys or tokens, or print them in chat.
- Open email, chat, banking, or any site or account unrelated to this build.
- Use paid or cloud LLM APIs. Inference stays on this machine.
- Stop or change other containers, services or projects on this machine.
