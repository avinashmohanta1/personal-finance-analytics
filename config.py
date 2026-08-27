"""
Central configuration for the Personal Finance Analytics pipeline.
DB credentials are read from environment variables so nothing sensitive
is hardcoded or committed to git.

Set these before running the pipeline, e.g. on Windows PowerShell:
    $env:PFA_DB_PASSWORD="your_password"
or create a .env file (see .env.example) and load it with python-dotenv.
"""
import os

DB_CONFIG = {
    "host": os.getenv("PFA_DB_HOST", "localhost"),
    "port": int(os.getenv("PFA_DB_PORT", "3306")),
    "user": os.getenv("PFA_DB_USER", "root"),
    "password": os.getenv("PFA_DB_PASSWORD", ""),
    "database": os.getenv("PFA_DB_NAME", "personal_finance_analytics"),
}

RAW_DATA_PATH = os.path.join("data", "raw", "budgetwise_synthetic_dirty.csv")
PROCESSED_DATA_PATH = os.path.join("data", "processed", "transactions_clean.csv")
REJECTED_DATA_PATH = os.path.join("data", "processed", "transactions_rejected.csv")

CANONICAL_CATEGORIES = [
    "Rent", "Food", "Bonus", "Salary", "Entertainment", "Education",
    "Travel", "Utilities", "Health", "Savings", "Other Income", "Others",
]

CANONICAL_PAYMENT_MODES = ["Cash", "Card", "UPI", "Bank Transfer"]

# Fuzzy-match confidence thresholds (0-100). Below this, a value is
# flagged rather than silently guessed.
CATEGORY_MATCH_THRESHOLD = 70
PAYMENT_MODE_MATCH_THRESHOLD = 65

# Conversion assumption: the dirty data mixes $ and ₹ symbols with no
# indication of a real multi-currency system (this is synthetic data),
# so we treat every amount as already being in INR regardless of the
# symbol attached, and simply strip the symbol. This assumption is
# documented here and in the README so it can be defended in interviews.
