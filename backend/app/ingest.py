"""Chunk docs/*.md, embed with nomic-embed-text, store in doc_chunks. Safe to re-run.

    python -m app.ingest
"""
import re

import psycopg

from . import config, llm


def chunk_markdown(text: str) -> list[str]:
    """One chunk per '##' section, each prefixed with the document title for context."""
    lines = text.strip().splitlines()
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else ""
    parts = re.split(r"(?m)^## ", "\n".join(lines[1:]))
    chunks = []
    for part in parts:
        body = part.strip()
        if not body:
            continue
        head, _, rest = body.partition("\n")
        chunks.append(f"{title} - {head.strip()}: {rest.strip()}" if rest.strip() else f"{title}: {head.strip()}")
    return chunks


def run() -> None:
    files = sorted(config.DOCS_DIR.glob("*.md"))
    if not files:
        raise SystemExit(f"No documents in {config.DOCS_DIR}")
    rows = []
    for f in files:
        for i, chunk in enumerate(chunk_markdown(f.read_text(encoding="utf-8"))):
            rows.append((f.name, i, chunk, "[" + ",".join(f"{x:.6f}" for x in llm.embed(chunk, "document")) + "]"))
    with psycopg.connect(config.conninfo(admin=True)) as conn, conn.transaction():
        for source in {r[0] for r in rows}:
            conn.execute("DELETE FROM doc_chunks WHERE source = %s", (source,))
        for source, no, content, vec in rows:
            conn.execute(
                "INSERT INTO doc_chunks (source, chunk_no, content, embedding) VALUES (%s,%s,%s,%s::vector)",
                (source, no, content, vec),
            )
        n = conn.execute("SELECT count(*) FROM doc_chunks").fetchone()[0]
    print(f"ingest ok: {len(rows)} chunks from {len(files)} files; doc_chunks now holds {n}")


if __name__ == "__main__":
    run()
