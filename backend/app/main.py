"""Kestrel Assistant API.  Run: uvicorn app.main:app --port 8000"""
from __future__ import annotations

from pathlib import Path

import psycopg
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import chat, config, llm, voice

app = FastAPI(title="Kestrel Assistant")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

MAX_AUDIO_BYTES = 25 * 1024 * 1024


class Turn(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = []


@app.get("/health")
def health() -> dict:
    try:
        with psycopg.connect(config.conninfo(), connect_timeout=3) as conn:
            products = conn.execute("SELECT count(*) FROM products").fetchone()[0]
            chunks = conn.execute("SELECT count(*) FROM doc_chunks").fetchone()[0]
        db = {"database": True, "products": products, "doc_chunks": chunks}
    except Exception:  # noqa: BLE001
        db = {"database": False}
    return {"status": "ok", **db, **llm.status(), "whisper_model": config.WHISPER_MODEL,
            "contacts_source": "HubSpot" if config.HUBSPOT_SERVICE_KEY else "local sample data"}


@app.post("/chat")
def post_chat(req: ChatRequest) -> dict:
    try:
        return chat.answer(req.message, [t.model_dump() for t in req.history])
    except llm.LLMUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except psycopg.Error as e:
        raise HTTPException(status_code=503, detail=f"Database unavailable ({type(e).__name__})") from e


@app.post("/transcribe")
async def post_transcribe(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file too large (25 MB max)")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4"}:
        suffix = ".webm" if (file.content_type or "").startswith("audio/webm") else ".wav"
    try:
        return voice.transcribe_bytes(data, suffix)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Could not transcribe this audio ({type(e).__name__})") from e
