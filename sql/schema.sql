-- Personal Finance Analytics & Spending Intelligence Platform
-- MySQL schema

CREATE DATABASE IF NOT EXISTS personal_finance_analytics;
USE personal_finance_analytics;

-- Dimension: categories
CREATE TABLE IF NOT EXISTS categories (
    category_id   INT AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(50) NOT NULL UNIQUE
);

-- Dimension: users (surrogate table built from distinct user_ids seen in the data)
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(10) PRIMARY KEY
);

-- Fact table: cleaned transactions
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id   VARCHAR(10) PRIMARY KEY,
    user_id          VARCHAR(10) NOT NULL,
    txn_date         DATE,
    transaction_type ENUM('Income', 'Expense') NOT NULL,
    category_id      INT,
    amount           DECIMAL(12, 2) NOT NULL,
    payment_mode     ENUM('Cash', 'Card', 'UPI', 'Bank Transfer'),
    location         VARCHAR(50),
    notes            VARCHAR(255),
    FOREIGN KEY (user_id) REFERENCES users(user_id),
    FOREIGN KEY (category_id) REFERENCES categories(category_id),
    INDEX idx_txn_date (txn_date),
    INDEX idx_user_id (user_id),
    INDEX idx_category (category_id),
    INDEX idx_type (transaction_type)
);

-- Fact table: rejected/incomplete rows, preserved for audit rather than deleted
CREATE TABLE IF NOT EXISTS transactions_rejected (
    transaction_id    VARCHAR(10),
    user_id           VARCHAR(10),
    txn_date          DATE,
    transaction_type  VARCHAR(20),
    category           VARCHAR(50),
    amount            DECIMAL(12, 2),
    payment_mode      VARCHAR(30),
    location          VARCHAR(50),
    notes             VARCHAR(255)
);

-- Audit table: one row per cleaning step, per pipeline run
CREATE TABLE IF NOT EXISTS data_quality_log (
    log_id          INT AUTO_INCREMENT PRIMARY KEY,
    run_id          VARCHAR(36) NOT NULL,
    run_timestamp   DATETIME NOT NULL,
    step_name       VARCHAR(100) NOT NULL,
    rows_affected   INT NOT NULL,
    detail          VARCHAR(255)
);

-- Audit table: one row per pipeline execution, high-level summary
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id            VARCHAR(36) PRIMARY KEY,
    run_timestamp     DATETIME NOT NULL,
    raw_row_count     INT NOT NULL,
    clean_row_count   INT NOT NULL,
    rejected_row_count INT NOT NULL,
    status            ENUM('SUCCESS', 'FAILED') NOT NULL,
    error_message     VARCHAR(500)
);
