"""Create schema, read-only role and seed data. Safe to run any number of times.

    python -m app.seed
"""
import psycopg
from psycopg import sql

from . import config

PRODUCTS = [
    ("KS-CAB-001", "USB-C Cable 1m", 420, 100, "4.50"),
    ("KS-CHG-002", "65W GaN Charger", 35, 50, "22.00"),
    ("KS-HUB-003", "7-in-1 USB-C Hub", 0, 30, "31.00"),
    ("KS-MOU-004", "Wireless Mouse", 210, 80, "9.75"),
    ("KS-KEY-005", "Mechanical Keyboard", 18, 25, "38.00"),
    ("KS-HDS-006", "USB Headset", 95, 40, "17.50"),
]
SALES_ORDERS = [("SO-1003", "Bluepeak Retail", "KS-CHG-002", 40, "pending")]
PURCHASE_ORDERS = [("PO-2001", "KS-HUB-003", 100, "2027-01-05")]


def run() -> None:
    if not config.ADMIN_PASSWORD or not config.RO_PASSWORD:
        raise SystemExit("POSTGRES_PASSWORD and KESTREL_RO_PASSWORD must be set in .env")

    with psycopg.connect(config.conninfo(admin=True), autocommit=True) as conn:
        conn.execute(config.SCHEMA_SQL.read_text(encoding="utf-8"))

        role = sql.Identifier(config.RO_USER)
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (config.RO_USER,)).fetchone()
        verb = "ALTER" if exists else "CREATE"
        conn.execute(
            sql.SQL("{} ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                sql.SQL(verb), role, sql.Literal(config.RO_PASSWORD)
            )
        )
        db = sql.Identifier(config.DB_NAME)
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db, role))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        conn.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(role))
        conn.execute(
            sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {}").format(role)
        )
        # Belt and braces: the app session can never write, whatever it asks for.
        conn.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))

        with conn.transaction():
            for p in PRODUCTS:
                conn.execute(
                    """INSERT INTO products (sku, name, stock, reorder_level, unit_price_usd)
                       VALUES (%s,%s,%s,%s,%s)
                       ON CONFLICT (sku) DO UPDATE SET name=EXCLUDED.name, stock=EXCLUDED.stock,
                         reorder_level=EXCLUDED.reorder_level, unit_price_usd=EXCLUDED.unit_price_usd""",
                    p,
                )
            for o in SALES_ORDERS:
                conn.execute(
                    """INSERT INTO sales_orders (order_no, customer, sku, qty, status)
                       VALUES (%s,%s,%s,%s,%s)
                       ON CONFLICT (order_no) DO UPDATE SET customer=EXCLUDED.customer,
                         sku=EXCLUDED.sku, qty=EXCLUDED.qty, status=EXCLUDED.status""",
                    o,
                )
            for o in PURCHASE_ORDERS:
                conn.execute(
                    """INSERT INTO purchase_orders (po_no, sku, qty, due_date)
                       VALUES (%s,%s,%s,%s)
                       ON CONFLICT (po_no) DO UPDATE SET sku=EXCLUDED.sku, qty=EXCLUDED.qty,
                         due_date=EXCLUDED.due_date""",
                    o,
                )
        counts = {
            t: conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))).fetchone()[0]
            for t in ("products", "sales_orders", "purchase_orders", "doc_chunks")
        }
    print("seed ok:", counts)


if __name__ == "__main__":
    run()
