from pathlib import Path

import psycopg

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def connect(database_url: str) -> psycopg.Connection:
    # autocommit=True: every write happens inside an explicit
    # `with conn.transaction():` block, so commit points are easy to see.
    return psycopg.connect(database_url, autocommit=True)


def apply_schema(conn: psycopg.Connection) -> None:
    for name in ("schema.sql", "rising.sql"):
        conn.execute((SQL_DIR / name).read_text())
