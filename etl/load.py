"""
Load stage: writes the clean DataFrame, rejected rows, and the
data-quality audit trail into MySQL.

Uses SQLAlchemy + mysql-connector-python. Assumes sql/schema.sql has
already been run once to create the database and tables (pipeline.py
does this automatically on first run).
"""
import logging
import uuid
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine, text

from config import DB_CONFIG

logger = logging.getLogger(__name__)


def get_engine():
    url = (
        f"mysql+mysqlconnector://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
    )
    return create_engine(url)


def ensure_schema(engine, schema_path="sql/schema.sql"):
    """Runs schema.sql idempotently (CREATE ... IF NOT EXISTS everywhere)."""
    with open(schema_path) as f:
        statements = [s.strip() for s in f.read().split(";") if s.strip()]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
    logger.info("Schema ensured (tables created if they did not already exist)")


def load_dimensions(engine, clean_df, categories):
    users = pd.DataFrame({"user_id": sorted(clean_df["user_id"].unique())})
    with engine.begin() as conn:
        for uid in users["user_id"]:
            conn.execute(
                text("INSERT IGNORE INTO users (user_id) VALUES (:uid)"), {"uid": uid}
            )
        for cat in categories:
            conn.execute(
                text("INSERT IGNORE INTO categories (category_name) VALUES (:cat)"), {"cat": cat}
            )
    logger.info(f"Loaded {len(users)} users and {len(categories)} categories")


def load_transactions(engine, clean_df):
    with engine.connect() as conn:
        cat_map = dict(conn.execute(text("SELECT category_name, category_id FROM categories")).fetchall())

    df = clean_df.copy()
    df["category_id"] = df["category"].map(cat_map)
    df = df.rename(columns={"date": "txn_date"})
    cols = ["transaction_id", "user_id", "txn_date", "transaction_type",
            "category_id", "amount", "payment_mode", "location", "notes"]
    df[cols].to_sql("transactions", engine, if_exists="append", index=False, method="multi", chunksize=1000)
    logger.info(f"Loaded {len(df)} transactions")


def load_rejected(engine, rejected_df):
    df = rejected_df.rename(columns={"date": "txn_date"})
    df.to_sql("transactions_rejected", engine, if_exists="append", index=False, method="multi", chunksize=1000)
    logger.info(f"Loaded {len(df)} rejected rows for audit")


def load_quality_log(engine, quality_log, run_id, run_timestamp):
    rows = [
        {"run_id": run_id, "run_timestamp": run_timestamp, "step_name": e["step"],
         "rows_affected": e["rows_affected"], "detail": e["detail"]}
        for e in quality_log
    ]
    pd.DataFrame(rows).to_sql("data_quality_log", engine, if_exists="append", index=False)
    logger.info(f"Logged {len(rows)} quality-check entries for run {run_id}")


def log_pipeline_run(engine, run_id, run_timestamp, raw_count, clean_count, rejected_count,
                      status="SUCCESS", error_message=None):
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO pipeline_runs
                (run_id, run_timestamp, raw_row_count, clean_row_count, rejected_row_count, status, error_message)
            VALUES (:run_id, :ts, :raw, :clean, :rejected, :status, :error)
        """), {
            "run_id": run_id, "ts": run_timestamp, "raw": raw_count,
            "clean": clean_count, "rejected": rejected_count,
            "status": status, "error": error_message,
        })
    logger.info(f"Pipeline run {run_id} logged with status={status}")


def load(clean_df, rejected_df, quality_log, categories, raw_row_count):
    engine = get_engine()
    ensure_schema(engine)

    run_id = str(uuid.uuid4())
    run_timestamp = datetime.now()

    try:
        load_dimensions(engine, clean_df, categories)
        load_transactions(engine, clean_df)
        load_rejected(engine, rejected_df)
        load_quality_log(engine, quality_log, run_id, run_timestamp)
        log_pipeline_run(engine, run_id, run_timestamp, raw_row_count, len(clean_df), len(rejected_df))
    except Exception as e:
        log_pipeline_run(engine, run_id, run_timestamp, raw_row_count, len(clean_df), len(rejected_df),
                          status="FAILED", error_message=str(e)[:500])
        raise

    return run_id
