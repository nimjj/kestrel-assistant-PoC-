-- Idempotent schema. Safe to run repeatedly.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS products (
    sku            TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    stock          INTEGER NOT NULL CHECK (stock >= 0),
    reorder_level  INTEGER NOT NULL CHECK (reorder_level >= 0),
    unit_price_usd NUMERIC(10,2) NOT NULL CHECK (unit_price_usd >= 0)
);

CREATE TABLE IF NOT EXISTS sales_orders (
    order_no TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    sku      TEXT NOT NULL REFERENCES products(sku),
    qty      INTEGER NOT NULL CHECK (qty > 0),
    status   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_no    TEXT PRIMARY KEY,
    sku      TEXT NOT NULL REFERENCES products(sku),
    qty      INTEGER NOT NULL CHECK (qty > 0),
    due_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_chunks (
    id        SERIAL PRIMARY KEY,
    source    TEXT NOT NULL,
    chunk_no  INTEGER NOT NULL,
    content   TEXT NOT NULL,
    embedding vector(768) NOT NULL,
    UNIQUE (source, chunk_no)
);
