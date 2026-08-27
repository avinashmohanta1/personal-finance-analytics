"""
Extract stage: read the raw BudgetWise CSV exactly as-is.
No cleaning happens here on purpose — this stage is only responsible
for getting the raw data into memory and doing a lightweight structural
sanity check (right columns, non-empty), so that data-quality issues
are fully isolated to the transform stage.
"""
import pandas as pd
import logging

logger = logging.getLogger(__name__)

EXPECTED_COLUMNS = [
    "transaction_id", "user_id", "date", "transaction_type",
    "category", "amount", "payment_mode", "location", "notes",
]


def extract(path: str) -> pd.DataFrame:
    logger.info(f"Extracting raw data from {path}")
    df = pd.read_csv(path, dtype=str)  # read everything as string; typing happens in transform

    missing_cols = set(EXPECTED_COLUMNS) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Raw file is missing expected columns: {missing_cols}")

    if df.empty:
        raise ValueError("Raw file has no rows")

    logger.info(f"Extracted {len(df)} raw rows, {len(df.columns)} columns")
    return df
