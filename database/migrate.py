"""Idempotent, versioned SQL migration runner for ProcureAI PostgreSQL."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path

import psycopg2

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def get_connection(
    host: str | None = None,
    port: int | None = None,
    dbname: str | None = None,
    user: str | None = None,
    password: str | None = None,
):
    return psycopg2.connect(
        host=host or os.getenv("DB_HOST", "localhost"),
        port=int(port or os.getenv("DB_PORT", "5432")),
        dbname=dbname or os.getenv("DB_NAME", "procureai_db"),
        user=user or os.getenv("DB_USER", "procure_admin"),
        password=password or os.getenv("DB_PASSWORD", "procure_secret_password"),
    )


def apply_migrations(conn) -> list[str]:
    applied_now: list[str] = []
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(100) PRIMARY KEY,
                    checksum VARCHAR(64) NOT NULL,
                    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            cur.execute("SELECT version, checksum FROM schema_migrations;")
            existing = {row[0]: row[1] for row in cur.fetchall()}

    migration_files = sorted(MIGRATIONS_DIR.glob("V*.sql"))
    for path in migration_files:
        version = path.stem
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()

        if version in existing:
            if existing[version] != checksum:
                raise RuntimeError(
                    f"Checksum mismatch for already-applied migration {version}: "
                    f"expected {existing[version]}, got {checksum}"
                )
            continue

        with conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                cur.execute(
                    "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s);",
                    (version, checksum),
                )
        applied_now.append(version)

    return applied_now


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply versioned SQL migrations to ProcureAI DB.")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--dbname", default=None)
    parser.add_argument("--user", default=None)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()

    conn = get_connection(args.host, args.port, args.dbname, args.user, args.password)
    try:
        applied = apply_migrations(conn)
        if applied:
            print("Applied migrations:", ", ".join(applied))
        else:
            print("Database schema is already up to date.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
