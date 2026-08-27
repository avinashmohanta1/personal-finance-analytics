"""
Personal Finance Analytics & Spending Intelligence Platform
Streamlit dashboard.

Run with:
    streamlit run dashboard/app.py

Tries to read live data from MySQL first (via config.py). If the DB
isn't reachable, falls back to the processed CSV in data/processed/ so
the dashboard is still demoable without a DB connection.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st
from sqlalchemy import create_engine

from config import DB_CONFIG, PROCESSED_DATA_PATH

sns.set_style("whitegrid")
st.set_page_config(page_title="Personal Finance Analytics", layout="wide")


@st.cache_data(ttl=300)
def load_data():
    try:
        url = (
            f"mysql+mysqlconnector://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
            f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
        )
        engine = create_engine(url)
        query = """
            SELECT t.transaction_id, t.user_id, t.txn_date AS date, t.transaction_type,
                   c.category_name AS category, t.amount, t.payment_mode, t.location
            FROM transactions t
            LEFT JOIN categories c ON t.category_id = c.category_id
        """
        df = pd.read_sql(query, engine)
        source = "MySQL"
    except Exception:
        df = pd.read_csv(PROCESSED_DATA_PATH, parse_dates=["date"])
        source = "local CSV (data/processed/) -- MySQL not reachable"
    df["date"] = pd.to_datetime(df["date"])
    return df, source


df, source = load_data()
st.sidebar.caption(f"Data source: {source}")

# ---------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------
st.sidebar.header("Filters")

min_date, max_date = df["date"].min(), df["date"].max()
date_range = st.sidebar.date_input("Date range", value=(min_date, max_date),
                                    min_value=min_date, max_value=max_date)

txn_types = st.sidebar.multiselect("Transaction type", options=sorted(df["transaction_type"].unique()),
                                    default=sorted(df["transaction_type"].unique()))

categories = st.sidebar.multiselect("Category", options=sorted(df["category"].dropna().unique()),
                                     default=sorted(df["category"].dropna().unique()))

users = st.sidebar.multiselect("User", options=sorted(df["user_id"].unique()), default=[])

mask = (
    (df["date"] >= pd.to_datetime(date_range[0])) &
    (df["date"] <= pd.to_datetime(date_range[1])) &
    (df["transaction_type"].isin(txn_types)) &
    (df["category"].isin(categories))
)
if users:
    mask &= df["user_id"].isin(users)

fdf = df[mask].copy()

# ---------------------------------------------------------------------
# Header + KPIs
# ---------------------------------------------------------------------
st.title("💰 Personal Finance Analytics & Spending Intelligence Platform")
st.caption("BudgetWise dataset, cleaned via a custom fuzzy-matching ETL pipeline")

total_income = fdf.loc[fdf["transaction_type"] == "Income", "amount"].sum()
total_expense = fdf.loc[fdf["transaction_type"] == "Expense", "amount"].sum()
net_savings = total_income - total_expense
savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0
top_category = (
    fdf.loc[fdf["transaction_type"] == "Expense"].groupby("category")["amount"].sum().idxmax()
    if not fdf.loc[fdf["transaction_type"] == "Expense"].empty else "N/A"
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Income", f"₹{total_income:,.0f}")
k2.metric("Total Expense", f"₹{total_expense:,.0f}")
k3.metric("Net Savings", f"₹{net_savings:,.0f}")
k4.metric("Savings Rate", f"{savings_rate:.1f}%")
k5.metric("Top Category", top_category)

st.divider()

# ---------------------------------------------------------------------
# Trend + category breakdown
# ---------------------------------------------------------------------
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Monthly Income vs Expense")
    monthly = fdf.groupby([fdf["date"].dt.to_period("M").astype(str), "transaction_type"])["amount"] \
        .sum().reset_index()
    monthly.columns = ["month", "transaction_type", "amount"]
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.lineplot(data=monthly, x="month", y="amount", hue="transaction_type", marker="o", ax=ax)
    ax.set_xlabel("")
    ax.set_ylabel("Amount (₹)")
    plt.xticks(rotation=45)
    st.pyplot(fig)

with col2:
    st.subheader("Spend by Category")
    cat_spend = fdf.loc[fdf["transaction_type"] == "Expense"].groupby("category")["amount"].sum() \
        .sort_values(ascending=False)
    fig2, ax2 = plt.subplots(figsize=(5, 4))
    sns.barplot(x=cat_spend.values, y=cat_spend.index, ax=ax2, palette="viridis")
    ax2.set_xlabel("Amount (₹)")
    st.pyplot(fig2)

st.divider()

col3, col4 = st.columns(2)

with col3:
    st.subheader("Payment Mode Breakdown")
    pm = fdf.loc[fdf["transaction_type"] == "Expense", "payment_mode"].value_counts()
    fig3, ax3 = plt.subplots(figsize=(5, 4))
    ax3.pie(pm.values, labels=pm.index, autopct="%1.0f%%", startangle=90)
    ax3.axis("equal")
    st.pyplot(fig3)

with col4:
    st.subheader("Spend by City")
    loc = fdf.loc[fdf["transaction_type"] == "Expense"].groupby("location")["amount"].sum() \
        .sort_values(ascending=False).head(10)
    fig4, ax4 = plt.subplots(figsize=(5, 4))
    sns.barplot(x=loc.values, y=loc.index, ax=ax4, palette="mako")
    ax4.set_xlabel("Amount (₹)")
    st.pyplot(fig4)

st.divider()

# ---------------------------------------------------------------------
# Anomaly / spending intelligence panel
# ---------------------------------------------------------------------
st.subheader("⚠️ Anomaly Detection: unusually large transactions")
st.caption("Flags expenses more than 3 standard deviations above their category's mean")

exp = fdf.loc[fdf["transaction_type"] == "Expense"].copy()
stats = exp.groupby("category")["amount"].agg(["mean", "std"]).rename(columns={"mean": "cat_mean", "std": "cat_std"})
exp = exp.join(stats, on="category")
exp["z_score"] = (exp["amount"] - exp["cat_mean"]) / exp["cat_std"].replace(0, np.nan)
anomalies = exp[exp["z_score"] > 3].sort_values("z_score", ascending=False)

if anomalies.empty:
    st.info("No anomalies found in the current filter selection.")
else:
    st.dataframe(
        anomalies[["transaction_id", "user_id", "date", "category", "amount", "payment_mode", "z_score"]]
        .assign(z_score=lambda d: d["z_score"].round(2))
        .reset_index(drop=True),
        use_container_width=True,
    )

st.divider()
with st.expander("Show filtered raw transactions"):
    st.dataframe(fdf.reset_index(drop=True), use_container_width=True)
