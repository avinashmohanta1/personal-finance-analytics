"""
Main entry point for the Personal Finance Analytics ETL pipeline.

Usage:
    python pipeline.py

Reads data/raw/budgetwise_synthetic_dirty.csv, cleans it, and loads the
result into MySQL (database name/creds come from config.py / env vars).
Also writes clean + rejected CSVs to data/processed/ so the dashboard
can run standalone even before MySQL is set up.
"""
import logging
import sys
from dotenv import load_dotenv
load_dotenv()
from config import RAW_DATA_PATH, PROCESSED_DATA_PATH, REJECTED_DATA_PATH, CANONICAL_CATEGORIES
from etl.extract import extract
from etl.transform import transform
from etl import load as load_module

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def main():
    logger.info("=== Personal Finance Analytics pipeline starting ===")

    raw_df = extract(RAW_DATA_PATH)
    clean_df, rejected_df, quality_log = transform(raw_df)

    # Always write processed CSVs locally, regardless of DB availability
    clean_df.to_csv(PROCESSED_DATA_PATH, index=False)
    rejected_df.to_csv(REJECTED_DATA_PATH, index=False)
    logger.info(f"Wrote clean data to {PROCESSED_DATA_PATH}")
    logger.info(f"Wrote rejected data to {REJECTED_DATA_PATH}")

    try:
        run_id = load_module.load(
            clean_df, rejected_df, quality_log, CANONICAL_CATEGORIES, raw_row_count=len(raw_df)
        )
        logger.info(f"=== Pipeline finished successfully. run_id={run_id} ===")
    except Exception as e:
        logger.error(f"MySQL load failed: {e}")
        logger.error("Clean/rejected CSVs were still written to data/processed/ -- "
                      "you can run the dashboard against those directly while you fix the DB connection.")
        raise


if __name__ == "__main__":
    main()
