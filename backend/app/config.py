"""Settings, read from the environment / project-root .env. Never printed."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


DB_HOST = _get("DB_HOST", "127.0.0.1")
DB_PORT = int(_get("DB_PORT", "5433"))
DB_NAME = _get("POSTGRES_DB", "kestrel")
ADMIN_USER = _get("POSTGRES_USER", "kestrel_admin")
ADMIN_PASSWORD = _get("POSTGRES_PASSWORD")
RO_USER = _get("KESTREL_RO_USER", "kestrel_ro")
RO_PASSWORD = _get("KESTREL_RO_PASSWORD")

OLLAMA_URL = _get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = _get("LLM_MODEL", "llama3.1:8b")
EMBED_MODEL = _get("EMBED_MODEL", "nomic-embed-text")
WHISPER_MODEL = _get("WHISPER_MODEL", "small")
HUBSPOT_SERVICE_KEY = _get("HUBSPOT_SERVICE_KEY")

DOCS_DIR = ROOT / "docs"
SCHEMA_SQL = ROOT / "db" / "schema.sql"
CONTACTS_CSV = ROOT / "hubspot_import.csv"


def conninfo(admin: bool = False) -> str:
    user, pw = (ADMIN_USER, ADMIN_PASSWORD) if admin else (RO_USER, RO_PASSWORD)
    return f"host={DB_HOST} port={DB_PORT} dbname={DB_NAME} user={user} password={pw}"
