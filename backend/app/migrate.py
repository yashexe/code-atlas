"""Apply SQL migrations in order, tracked in schema_migrations.

Usage: python -m app.migrate
"""
import os
import sys

from sqlalchemy import text

from .db import engine

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "..", "migrations")


def run() -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(name VARCHAR(255) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
            )
        )
        applied = {
            row[0] for row in conn.execute(text("SELECT name FROM schema_migrations"))
        }

    for fname in sorted(os.listdir(MIGRATIONS_DIR)):
        if not fname.endswith(".sql") or fname in applied:
            continue
        path = os.path.join(MIGRATIONS_DIR, fname)
        with open(path) as f:
            sql = f.read()
        with engine.begin() as conn:
            conn.execute(text(sql))
            conn.execute(
                text("INSERT INTO schema_migrations (name) VALUES (:n)"), {"n": fname}
            )
        print(f"applied {fname}")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:  # pragma: no cover
        print(f"migration failed: {exc}", file=sys.stderr)
        sys.exit(1)
    print("migrations up to date")
