from __future__ import annotations

import os
from typing import Optional

import pandas as pd
import psycopg2

from app.movement_provenance import attach_movement_provenance, export_real_operational_training_df

LEDGER_COLUMNS = [
    "id",
    "item_id",
    "sku",
    "movement_type",
    "quantity_delta",
    "stock_after",
    "reference_code",
    "reason",
    "data_provenance",
    "demand_source",
    "movement_date",
    "created_at",
]


def _get_db_params() -> dict:
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "procureai_db"),
        "user": os.getenv("DB_USER", "procure_admin"),
        "password": os.getenv("DB_PASSWORD", "procure_secret_password"),
        "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "5")),
    }


def load_movements_from_postgres(sku: Optional[str] = None) -> pd.DataFrame:
    """Loads inventory_movements directly from live PostgreSQL (never from CSV)."""
    conn = psycopg2.connect(**_get_db_params())
    try:
        base_sql = (
            "SELECT id, item_id, sku, movement_type, quantity_delta, stock_after, "
            "reference_code, reason, data_provenance, demand_source, movement_date, created_at "
            "FROM inventory_movements "
        )
        with conn.cursor() as cur:
            if sku:
                cur.execute(
                    base_sql + "WHERE sku = %s ORDER BY movement_date ASC, created_at ASC, id ASC",
                    (sku.strip(),),
                )
            else:
                cur.execute(base_sql + "ORDER BY movement_date ASC, created_at ASC, id ASC")
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description] if cur.description else LEDGER_COLUMNS
        return pd.DataFrame(rows, columns=cols)
    finally:
        conn.close()


def export_movements_csv_from_postgres(
    output_csv_path: str,
    real_production_issues_only: bool = False,
    sku: Optional[str] = None,
) -> pd.DataFrame:
    """
    Exports a derived CSV snapshot directly from PostgreSQL.
    CSV files are derived outputs only and never the source of truth.
    """
    df = load_movements_from_postgres(sku=sku)
    tagged = attach_movement_provenance(df)
    if real_production_issues_only:
        out_df = export_real_operational_training_df(tagged, sku=sku)
    else:
        out_df = tagged

    out_dir = os.path.dirname(os.path.abspath(output_csv_path))
    os.makedirs(out_dir, exist_ok=True)
    out_df.to_csv(output_csv_path, index=False)
    return out_df
