"""
Transform stage: turn the messy raw BudgetWise data into a clean,
analysis-ready DataFrame.

Design principle: every cleaning step is a small, single-purpose
function that (a) does one transformation and (b) returns a count of
how many rows it affected. The pipeline stitches these together and
logs each step's impact into a data_quality_log, so the whole cleaning
process is auditable rather than a black box.
"""
import re
import logging
import pandas as pd
import numpy as np
from dateutil import parser as dateparser
from rapidfuzz import process, fuzz

from config import (
    CANONICAL_CATEGORIES,
    CANONICAL_PAYMENT_MODES,
    CATEGORY_MATCH_THRESHOLD,
    PAYMENT_MODE_MATCH_THRESHOLD,
)

logger = logging.getLogger(__name__)


def _log(quality_log, step, rows_affected, detail=""):
    quality_log.append({"step": step, "rows_affected": int(rows_affected), "detail": detail})
    logger.info(f"[{step}] rows_affected={rows_affected} {detail}")


# ---------------------------------------------------------------------
# Individual cleaning steps
# ---------------------------------------------------------------------

def drop_exact_duplicates(df, quality_log):
    before = len(df)
    df = df.drop_duplicates()
    _log(quality_log, "drop_exact_duplicates", before - len(df))
    return df


def dedup_transaction_id(df, quality_log):
    """
    Same transaction_id appearing more than once with different data is
    treated as a duplicate transaction record (not a legitimate repeat
    charge, since transaction_id is meant to be a unique key). We keep
    the first occurrence and log how many rows were dropped so this
    decision is visible, not silent.
    """
    before = len(df)
    df = df.drop_duplicates(subset="transaction_id", keep="first")
    _log(quality_log, "dedup_transaction_id", before - len(df),
         "kept first occurrence per transaction_id")
    return df


def parse_dates(df, quality_log):
    """
    Raw dates arrive in 3 mixed formats: YYYY-MM-DD, MM/DD/YYYY, and
    'Month DD YYYY'. dateutil.parser handles all three automatically.
    Unparseable or missing dates are kept as NaT and flagged, not
    dropped -- the row may still be usable for category/amount analysis.
    """
    def _parse(val):
        if pd.isna(val):
            return pd.NaT
        try:
            return dateparser.parse(str(val), dayfirst=False).date()
        except (ValueError, OverflowError):
            return pd.NaT

    parsed = df["date"].map(_parse)
    failed = parsed.isna().sum() - df["date"].isna().sum()
    df["date"] = pd.to_datetime(parsed)
    _log(quality_log, "parse_dates", failed, "values that failed to parse (excludes original nulls)")
    return df


def clean_amount(df, quality_log):
    """
    Strips currency symbols ($, Rs, Rs., ₹) and thousands-separator
    commas, converts to float. Negative values are treated as data
    entry errors for this dataset (expenses/income are both recorded
    as positive magnitudes elsewhere) and converted to absolute value,
    with the count logged so the assumption is visible and debatable.
    """
    raw = df["amount"].astype(str)
    had_symbol = raw.str.contains(r"[₹$]|Rs\.?", regex=True, na=False)
    cleaned = raw.str.replace(r"[₹$,]|Rs\.?", "", regex=True).str.strip()
    numeric = pd.to_numeric(cleaned, errors="coerce")

    negative_count = (numeric < 0).sum()
    numeric = numeric.abs()

    failed_parse = numeric.isna().sum() - df["amount"].isna().sum()

    df["amount"] = numeric
    _log(quality_log, "clean_amount_symbols", had_symbol.sum(), "currency symbols/commas stripped")
    _log(quality_log, "clean_amount_negative", negative_count, "negative amounts converted to absolute value")
    _log(quality_log, "clean_amount_unparseable", failed_parse, "amount values that could not be parsed as numeric")
    return df


def _fuzzy_map(value, choices, threshold):
    if pd.isna(value):
        return np.nan
    match, score, _ = process.extractOne(str(value), choices, scorer=fuzz.WRatio)
    return match if score >= threshold else np.nan


def clean_category(df, quality_log):
    before_unique = df["category"].nunique()
    mapped = df["category"].map(lambda v: _fuzzy_map(v, CANONICAL_CATEGORIES, CATEGORY_MATCH_THRESHOLD))
    unmatched = mapped.isna().sum() - df["category"].isna().sum()
    df["category"] = mapped
    _log(quality_log, "clean_category_fuzzy_match", before_unique,
         f"{before_unique} raw variants mapped to {len(CANONICAL_CATEGORIES)} canonical categories, "
         f"{unmatched} left unmatched")
    return df


def clean_payment_mode(df, quality_log):
    before_unique = df["payment_mode"].nunique()
    mapped = df["payment_mode"].map(lambda v: _fuzzy_map(v, CANONICAL_PAYMENT_MODES, PAYMENT_MODE_MATCH_THRESHOLD))
    unmatched = mapped.isna().sum() - df["payment_mode"].isna().sum()
    df["payment_mode"] = mapped
    _log(quality_log, "clean_payment_mode_fuzzy_match", before_unique,
         f"{before_unique} raw variants mapped to {len(CANONICAL_PAYMENT_MODES)} canonical modes, "
         f"{unmatched} left unmatched")
    return df


def clean_location(df, quality_log):
    """Locations are just case-inconsistent city names (e.g. PUNE / Pune / pune) -- title-case normalizes them."""
    before_unique = df["location"].nunique()
    df["location"] = df["location"].str.strip().str.title()
    after_unique = df["location"].nunique()
    _log(quality_log, "clean_location_casing", before_unique - after_unique,
         f"{before_unique} raw variants collapsed to {after_unique} cities")
    return df


def clean_transaction_type(df, quality_log):
    df["transaction_type"] = df["transaction_type"].str.strip().str.title()
    return df


def flag_missing_critical_fields(df, quality_log):
    """
    Rows missing a value in a field essential to analysis (date, amount,
    category, transaction_type) are flagged rather than silently
    dropped, so downstream users can choose to exclude or impute them.
    A row missing only 'notes' or 'location' is still fully usable.
    """
    critical = ["date", "amount", "category", "transaction_type"]
    df["is_incomplete"] = df[critical].isna().any(axis=1)
    incomplete_count = df["is_incomplete"].sum()
    _log(quality_log, "flag_missing_critical_fields", incomplete_count,
         f"rows missing one of {critical}")
    return df


# ---------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------

def transform(df: pd.DataFrame):
    """
    Runs the full cleaning sequence and returns (clean_df, quality_log).
    quality_log is a list of dicts, one per cleaning step, ready to be
    loaded straight into the data_quality_log table.
    """
    quality_log = []
    df = df.copy()

    df = drop_exact_duplicates(df, quality_log)
    df = dedup_transaction_id(df, quality_log)
    df = parse_dates(df, quality_log)
    df = clean_amount(df, quality_log)
    df = clean_category(df, quality_log)
    df = clean_payment_mode(df, quality_log)
    df = clean_location(df, quality_log)
    df = clean_transaction_type(df, quality_log)
    df = flag_missing_critical_fields(df, quality_log)

    # Split into clean vs rejected (missing critical fields) so the
    # dashboard/analytics layer works only with trustworthy rows,
    # while rejected rows are preserved for audit rather than deleted.
    clean_df = df[~df["is_incomplete"]].drop(columns=["is_incomplete"]).reset_index(drop=True)
    rejected_df = df[df["is_incomplete"]].drop(columns=["is_incomplete"]).reset_index(drop=True)

    logger.info(f"Transform complete: {len(clean_df)} clean rows, {len(rejected_df)} rejected rows")
    return clean_df, rejected_df, quality_log
