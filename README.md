# Personal Finance Analytics & Spending Intelligence Platform

An end-to-end ETL pipeline and analytics dashboard built on the [BudgetWise Personal Finance Dataset](https://www.kaggle.com/datasets/mohammedarfathr/budgetwise-personal-finance-dataset) (Kaggle) — an intentionally messy, ~15,800-row synthetic transactions dataset designed to simulate real-world data quality problems.

## Why this project

Most portfolio ETL projects use pre-cleaned data. This one deliberately doesn't: the raw dataset has ~30% corrupted values across dates, currency formatting, and category/payment-mode typos, so the project demonstrates *actual* data-cleaning engineering rather than a `df.dropna()` one-liner.

## Architecture

```
Raw CSV (data/raw/)
        |
        v
   extract.py  --> structural validation only, no cleaning
        |
        v
  transform.py --> date parsing, currency normalization, fuzzy-match
        |          category/payment_mode cleanup, dedup, null flagging
        v
    load.py    --> writes clean + rejected rows into MySQL,
        |          logs every cleaning step to data_quality_log
        v
      MySQL (personal_finance_analytics)
        |
        v
 dashboard/app.py (Streamlit) --> KPIs, trends, category breakdown,
                                   anomaly detection
```

## Data quality issues handled

| Issue | Example | Fix |
|---|---|---|
| 3 mixed date formats | `2020-08-02`, `11/28/2020`, `October 30 2020` | `dateutil.parser` (auto-detects format) |
| Currency chaos | `$2,030`, `₹212`, `-166` | Strip symbols/commas, cast to float, abs() negatives |
| Category typos (212 raw variants of 12 real categories) | `Entertainment`, `Enteertainment`, `Entertaimnent`... | Fuzzy string matching (RapidFuzz `WRatio`, threshold 70) against a canonical list |
| Payment mode typos (62 raw variants of 4 real modes) | `Cash`, `Caash`, `aCsh`... | Same fuzzy-matching approach, threshold 65 |
| Inconsistent city casing | `PUNE`, `Pune`, `pune` | `.str.title()` |
| Duplicate rows | 804 exact duplicates, 174 duplicate `transaction_id`s with different data | Dropped, keeping first occurrence, count logged |
| Missing critical fields | nulls in `date`, `amount`, `category`, `transaction_type` | Flagged and routed to a separate `transactions_rejected` audit table rather than silently dropped |

**Result on this run:** 15,836 raw rows → **14,235 clean rows** loaded for analytics + 623 rows preserved in the rejected/audit table.

Every cleaning step's row-count impact is logged into `data_quality_log`, keyed by a `run_id`, so the cleaning process is auditable and repeatable rather than a black box.

## Setup

1. **Clone/download this project**, then create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate   # venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```

2. **Set up MySQL credentials.** Copy `.env.example` to `.env` and fill in your local MySQL password, or set the `PFA_DB_*` environment variables directly. You do **not** need to create the database manually — `pipeline.py` runs `sql/schema.sql` automatically on first run.

3. **Run the ETL pipeline:**
   ```bash
   python pipeline.py
   ```
   This extracts, cleans, and loads the data into MySQL, and also writes `data/processed/transactions_clean.csv` as a local fallback.

4. **Run the dashboard:**
   ```bash
   streamlit run dashboard/app.py
   ```
   The dashboard reads from MySQL if reachable, otherwise falls back to the processed CSV automatically — so it's demoable even without a live DB connection.

5. **Explore the analytics queries** in `sql/analytics_queries.sql` directly in MySQL Workbench or the CLI — 20 queries covering trends, anomaly detection, savings rate, recurring transactions, and more.

## Project structure

```
personal-finance-analytics/
├── config.py                  # DB config + canonical category/payment lists
├── pipeline.py                 # Main entry point (extract -> transform -> load)
├── data/
│   ├── raw/                    # Original BudgetWise CSV
│   └── processed/              # Cleaned + rejected CSV output
├── etl/
│   ├── extract.py
│   ├── transform.py
│   └── load.py
├── sql/
│   ├── schema.sql
│   └── analytics_queries.sql
├── dashboard/
│   └── app.py                  # Streamlit dashboard
├── docs/
│   └── interview_qa.md
└── requirements.txt
```

## Key design decisions (and why)

- **Fuzzy matching over manual lookup dicts** for category/payment_mode: with 212 raw category variants, a hand-built dict doesn't scale or generalize; RapidFuzz's `WRatio` scorer against a small canonical list does, and the threshold makes the confidence level explicit and tunable.
- **Rejected rows are preserved, not deleted.** A `transactions_rejected` table keeps rows missing critical fields for audit, instead of silently dropping ~4% of the dataset.
- **Simple statistical anomaly detection (z-score) instead of ML.** For a "spending intelligence" feature, an interpretable z-score-based flag is easier to defend and reason about than a black-box model, and it's honest about what the project actually does.
- **Currency symbols treated as noise, not real multi-currency data.** Since this is synthetic data with no consistent FX logic, all amounts are treated as the same underlying currency once symbols are stripped — this assumption is stated explicitly rather than hidden.

## Sample insights (from this run)

- 12 real categories were hiding behind 212 corrupted spellings.
- ~6% of rows were exact or near-duplicate transactions.
- Z-score anomaly detection flags outlier transactions per category for review.
