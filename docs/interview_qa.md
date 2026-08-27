# Interview Q&A — Personal Finance Analytics & Spending Intelligence Platform

**Q: Walk me through your ETL pipeline.**
A: It's a classic Extract-Transform-Load split into three modules. `extract.py` reads the raw CSV and only does a structural check (right columns, non-empty) — no cleaning happens there on purpose, so I can reason about "did extraction work" separately from "did cleaning work." `transform.py` runs nine independent cleaning steps (dedup, date parsing, currency normalization, fuzzy-matched category/payment_mode cleanup, location casing, null flagging), each logging how many rows it touched. `load.py` writes the clean rows, the rejected rows, and the full cleaning audit trail into MySQL.

**Q: Why fuzzy matching instead of a manual mapping dictionary for categories?**
A: The raw category column had 212 unique values that were all typos of just 12 real categories — things like `Entertainment`, `Enteertainment`, `Entertaimnent`. A manual dict would be huge, fragile, and wouldn't generalize if a new typo pattern showed up. I used RapidFuzz's `WRatio` scorer to match each raw value against a canonical list of 12 categories, with a confidence threshold (70) below which a value would be flagged as unmatched instead of guessed. In this dataset every value matched — 0 unmatched — but the threshold means the pipeline degrades safely rather than silently mis-mapping low-confidence values.

**Q: How did you handle missing data?**
A: I didn't drop rows silently. Rows missing a value in a field essential to analysis (date, amount, category, transaction_type) get flagged and routed to a separate `transactions_rejected` table instead of the main `transactions` table. That way the ~4% of rows with critical gaps are preserved for audit rather than lost, and anyone querying the data knows exactly why a row isn't in the analytics set.

**Q: The data has both $ and ₹ symbols. How did you handle currency conversion?**
A: I made an explicit assumption, documented in the code and README: since this is synthetic data with no real FX logic behind the symbol choice, I treat every amount as the same underlying currency once the symbol is stripped, rather than pretending to do a real conversion I can't justify. In a real production system, I'd want a currency column and a proper FX rate table instead.

**Q: How does your anomaly detection work?**
A: For each category, I compute the mean and standard deviation of expense amounts, then flag any transaction where `(amount - category_mean) / category_std > 3` — a standard z-score outlier threshold. I intentionally used a transparent statistical rule instead of a black-box ML model, because it's something I can fully explain and defend, and it's honest about the scope of what the project does.

**Q: Why MySQL instead of a data lake / NoSQL store here?**
A: The cleaned data is structured, relational, and the analytics questions (trends by month, category, user) map naturally onto SQL joins and window functions. A data lake makes more sense for raw, high-volume, semi-structured data at scale — which is what I used for the traffic project instead. Picking the right store for the shape of the data was a deliberate choice, not a default.

**Q: What would you do differently at scale (millions of rows)?**
A: Batch the fuzzy-matching step (currently it maps unique values, not every row, so it already scales reasonably well since there are only ever as many fuzzy-match calls as unique raw values). I'd also move the pipeline from a single script to an orchestrated DAG (Airflow) with incremental/idempotent loads instead of full reprocessing, and add data quality checks as a formal pre-load gate rather than a post-hoc log.

**Q: How do you know your cleaning didn't introduce new errors?**
A: Every transform function returns a row-count of what it changed, and those counts are logged to `data_quality_log` per pipeline run, keyed by `run_id`. I sanity-checked outputs at each step during development — for example confirming all 212 raw category values collapsed to exactly the 12 canonical ones with zero unmatched, before wiring up the DB load.
