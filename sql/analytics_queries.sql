-- Personal Finance Analytics & Spending Intelligence Platform
-- Analytics queries -- run these against the `personal_finance_analytics` DB
-- after pipeline.py has loaded data.

USE personal_finance_analytics;

-- 1. Monthly income vs expense trend
SELECT
    DATE_FORMAT(txn_date, '%Y-%m') AS month,
    transaction_type,
    ROUND(SUM(amount), 2) AS total_amount
FROM transactions
GROUP BY month, transaction_type
ORDER BY month;

-- 2. Monthly net savings (income - expense)
SELECT
    DATE_FORMAT(txn_date, '%Y-%m') AS month,
    ROUND(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 2) AS income,
    ROUND(SUM(CASE WHEN transaction_type = 'Expense' THEN amount ELSE 0 END), 2) AS expense,
    ROUND(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE -amount END), 2) AS net_savings
FROM transactions
GROUP BY month
ORDER BY month;

-- 3. Top spending categories overall
SELECT c.category_name, ROUND(SUM(t.amount), 2) AS total_spent, COUNT(*) AS txn_count
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Expense'
GROUP BY c.category_name
ORDER BY total_spent DESC;

-- 4. Top spending category per user
SELECT user_id, category_name, total_spent FROM (
    SELECT
        t.user_id,
        c.category_name,
        SUM(t.amount) AS total_spent,
        RANK() OVER (PARTITION BY t.user_id ORDER BY SUM(t.amount) DESC) AS rnk
    FROM transactions t
    JOIN categories c ON t.category_id = c.category_id
    WHERE t.transaction_type = 'Expense'
    GROUP BY t.user_id, c.category_name
) ranked
WHERE rnk = 1;

-- 5. Month-over-month category spend growth (%)
WITH monthly_cat AS (
    SELECT
        DATE_FORMAT(t.txn_date, '%Y-%m') AS month,
        c.category_name,
        SUM(t.amount) AS total_spent
    FROM transactions t
    JOIN categories c ON t.category_id = c.category_id
    WHERE t.transaction_type = 'Expense'
    GROUP BY month, c.category_name
)
SELECT
    month, category_name, total_spent,
    LAG(total_spent) OVER (PARTITION BY category_name ORDER BY month) AS prev_month_spent,
    ROUND(
        (total_spent - LAG(total_spent) OVER (PARTITION BY category_name ORDER BY month))
        / NULLIF(LAG(total_spent) OVER (PARTITION BY category_name ORDER BY month), 0) * 100, 1
    ) AS pct_change
FROM monthly_cat
ORDER BY category_name, month;

-- 6. Spending by payment mode
SELECT payment_mode, ROUND(SUM(amount), 2) AS total_amount, COUNT(*) AS txn_count
FROM transactions
WHERE transaction_type = 'Expense'
GROUP BY payment_mode
ORDER BY total_amount DESC;

-- 7. Spending by city/location
SELECT location, ROUND(SUM(amount), 2) AS total_amount
FROM transactions
WHERE transaction_type = 'Expense' AND location IS NOT NULL
GROUP BY location
ORDER BY total_amount DESC;

-- 8. Per-user monthly average spend
SELECT
    user_id,
    ROUND(AVG(monthly_total), 2) AS avg_monthly_spend
FROM (
    SELECT user_id, DATE_FORMAT(txn_date, '%Y-%m') AS month, SUM(amount) AS monthly_total
    FROM transactions
    WHERE transaction_type = 'Expense'
    GROUP BY user_id, month
) t
GROUP BY user_id
ORDER BY avg_monthly_spend DESC;

-- 9. Anomaly detection: transactions > 3 standard deviations above their category's mean
WITH stats AS (
    SELECT
        category_id,
        AVG(amount) AS avg_amount,
        STDDEV(amount) AS std_amount
    FROM transactions
    WHERE transaction_type = 'Expense'
    GROUP BY category_id
)
SELECT
    t.transaction_id, t.user_id, t.txn_date, c.category_name, t.amount,
    s.avg_amount, s.std_amount,
    ROUND((t.amount - s.avg_amount) / NULLIF(s.std_amount, 0), 2) AS z_score
FROM transactions t
JOIN stats s ON t.category_id = s.category_id
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Expense'
  AND (t.amount - s.avg_amount) / NULLIF(s.std_amount, 0) > 3
ORDER BY z_score DESC;

-- 10. Recurring transaction detection: same user, same category, same amount, 3+ months
SELECT user_id, category_id, amount, COUNT(DISTINCT DATE_FORMAT(txn_date, '%Y-%m')) AS months_seen
FROM transactions
WHERE transaction_type = 'Expense'
GROUP BY user_id, category_id, amount
HAVING months_seen >= 3
ORDER BY months_seen DESC;

-- 11. Income sources breakdown
SELECT c.category_name, ROUND(SUM(t.amount), 2) AS total_income, COUNT(*) AS txn_count
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Income'
GROUP BY c.category_name
ORDER BY total_income DESC;

-- 12. Savings rate per user (savings / income, %)
SELECT
    user_id,
    ROUND(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 2) AS total_income,
    ROUND(SUM(CASE WHEN transaction_type = 'Expense' THEN amount ELSE 0 END), 2) AS total_expense,
    ROUND(
        (SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE -amount END))
        / NULLIF(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 0) * 100, 1
    ) AS savings_rate_pct
FROM transactions
GROUP BY user_id
ORDER BY savings_rate_pct DESC;

-- 13. Weekday vs weekend spending pattern
SELECT
    CASE WHEN DAYOFWEEK(txn_date) IN (1, 7) THEN 'Weekend' ELSE 'Weekday' END AS day_type,
    ROUND(AVG(amount), 2) AS avg_txn_amount,
    COUNT(*) AS txn_count
FROM transactions
WHERE transaction_type = 'Expense'
GROUP BY day_type;

-- 14. Highest single transactions overall (top 20)
SELECT t.transaction_id, t.user_id, t.txn_date, c.category_name, t.amount, t.payment_mode
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Expense'
ORDER BY t.amount DESC
LIMIT 20;

-- 15. Users with no income recorded (potential data gap / at-risk segment)
SELECT DISTINCT u.user_id
FROM users u
LEFT JOIN transactions t ON u.user_id = t.user_id AND t.transaction_type = 'Income'
WHERE t.transaction_id IS NULL;

-- 16. Category spend as % of total spend (overall mix)
SELECT
    c.category_name,
    ROUND(SUM(t.amount), 2) AS total_spent,
    ROUND(SUM(t.amount) * 100.0 / SUM(SUM(t.amount)) OVER (), 1) AS pct_of_total
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Expense'
GROUP BY c.category_name
ORDER BY pct_of_total DESC;

-- 17. Data quality summary: rows affected per cleaning step, latest run
SELECT step_name, rows_affected, detail
FROM data_quality_log
WHERE run_id = (SELECT run_id FROM pipeline_runs ORDER BY run_timestamp DESC LIMIT 1)
ORDER BY log_id;

-- 18. Pipeline run history (for demonstrating repeatability/observability)
SELECT run_id, run_timestamp, raw_row_count, clean_row_count, rejected_row_count, status
FROM pipeline_runs
ORDER BY run_timestamp DESC;

-- 19. Payment mode preference by category
SELECT c.category_name, t.payment_mode, COUNT(*) AS txn_count
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
WHERE t.transaction_type = 'Expense'
GROUP BY c.category_name, t.payment_mode
ORDER BY c.category_name, txn_count DESC;

-- 20. Rejected-row audit summary (why rows were excluded from analysis)
SELECT
    SUM(txn_date IS NULL) AS missing_date,
    SUM(amount IS NULL) AS missing_amount,
    SUM(category IS NULL) AS missing_category,
    SUM(transaction_type IS NULL) AS missing_type,
    COUNT(*) AS total_rejected
FROM transactions_rejected;
