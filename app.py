"""Interactive Streamlit dashboard for Loan Default Risk Analysis."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from load_to_mysql import CREDIT_GRADES, PURPOSE_CATEGORIES  # noqa: E402

CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "credit_risk_cleaned.csv"
SUMMARY_JSON_PATH = PROJECT_ROOT / "data" / "processed" / "eda_summary.json"
ANALYSIS_SQL_PATH = PROJECT_ROOT / "sql" / "02_default_risk_analysis.sql"

GRADE_ORDER = ["A", "B", "C", "D", "E", "F", "G"]
INCOME_ORDER = ["< $30k", "$30k - $50k", "$50k - $75k", "$75k - $100k", "$100k+"]
LTI_ORDER = ["< 10%", "10% - 20%", "20% - 30%", "30%+"]


st.set_page_config(
    page_title="Loan Default Risk Analysis",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data
def load_clean_data() -> pd.DataFrame:
    return pd.read_csv(CLEAN_DATA_PATH)


@st.cache_data
def load_eda_summary() -> dict:
    return json.loads(SUMMARY_JSON_PATH.read_text(encoding="utf-8"))


@st.cache_data
def run_sql_queries() -> list[dict]:
    """Execute the 5 analytical SQL queries against an in-memory normalized database."""
    df = load_clean_data()
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE credit_grades (
            grade_code TEXT PRIMARY KEY,
            grade_rank INTEGER NOT NULL UNIQUE,
            risk_tier_label TEXT NOT NULL
        );
        CREATE TABLE loan_purposes (
            purpose_id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_intent TEXT NOT NULL UNIQUE,
            purpose_category TEXT NOT NULL
        );
        CREATE TABLE borrowers (
            borrower_id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_age INTEGER NOT NULL,
            person_income INTEGER NOT NULL,
            income_bracket TEXT NOT NULL,
            person_home_ownership TEXT NOT NULL,
            person_emp_length REAL NOT NULL,
            cb_person_default_on_file TEXT NOT NULL,
            cb_person_cred_hist_length INTEGER NOT NULL
        );
        CREATE TABLE loans (
            loan_id INTEGER PRIMARY KEY AUTOINCREMENT,
            borrower_id INTEGER NOT NULL,
            grade_code TEXT NOT NULL,
            purpose_id INTEGER NOT NULL,
            loan_amnt INTEGER NOT NULL,
            loan_int_rate REAL NOT NULL,
            loan_percent_income REAL NOT NULL,
            loan_status INTEGER NOT NULL
        );
        """
    )

    cur.executemany("INSERT INTO credit_grades VALUES (?, ?, ?)", CREDIT_GRADES)
    purposes = sorted(df["loan_intent"].unique())
    cur.executemany(
        "INSERT INTO loan_purposes (loan_intent, purpose_category) VALUES (?, ?)",
        [(p, PURPOSE_CATEGORIES.get(p, "Other")) for p in purposes],
    )
    purpose_map = {
        intent: pid
        for pid, intent in cur.execute("SELECT purpose_id, loan_intent FROM loan_purposes")
    }

    cur.executemany(
        """INSERT INTO borrowers (
            person_age, person_income, income_bracket,
            person_home_ownership, person_emp_length,
            cb_person_default_on_file, cb_person_cred_hist_length
        ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                int(r.person_age),
                int(r.person_income),
                str(r.income_bracket),
                str(r.person_home_ownership),
                float(r.person_emp_length),
                str(r.cb_person_default_on_file),
                int(r.cb_person_cred_hist_length),
            )
            for r in df.itertuples(index=False)
        ],
    )

    cur.executemany(
        """INSERT INTO loans (
            borrower_id, grade_code, purpose_id,
            loan_amnt, loan_int_rate, loan_percent_income, loan_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                idx + 1,
                str(r.loan_grade),
                purpose_map[str(r.loan_intent)],
                int(r.loan_amnt),
                float(r.loan_int_rate),
                float(r.loan_percent_income),
                int(r.loan_status),
            )
            for idx, r in enumerate(df.itertuples(index=False))
        ],
    )
    conn.commit()

    titles = [
        "1. Default Rate by Income Bracket (JOIN + CTE + Window Functions)",
        "2. Default Rate by Loan Purpose (JOIN + CTE + Window Functions)",
        "3. Default Rate by Credit Grade (LAG Step-Up & Cumulative Defaults)",
        "4. Multi-Dimensional Risk Matrix: Top-Risk Purposes per Grade",
        "5. Loan-to-Income Quartiles & Prior Default Impact (NTILE)",
    ]

    raw_sql = ANALYSIS_SQL_PATH.read_text(encoding="utf-8")
    statements = []
    for raw_stmt in raw_sql.split(";"):
        non_comment = [
            line
            for line in raw_stmt.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        if not non_comment or non_comment[0].strip().upper().startswith("USE "):
            continue
        statements.append("\n".join(non_comment))

    results = []
    for idx, stmt in enumerate(statements):
        res_df = pd.read_sql_query(stmt, conn)
        title = titles[idx] if idx < len(titles) else f"Query {idx + 1}"
        results.append({"title": title, "sql": stmt, "df": res_df})

    conn.close()
    return results


def render_sidebar(df: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.header("Portfolio Filters")

    selected_grades = st.sidebar.multiselect(
        "Credit Grade",
        options=GRADE_ORDER,
        default=GRADE_ORDER,
    )
    selected_incomes = st.sidebar.multiselect(
        "Income Bracket",
        options=INCOME_ORDER,
        default=INCOME_ORDER,
    )
    purposes = sorted(df["loan_intent"].unique().tolist())
    selected_purposes = st.sidebar.multiselect(
        "Loan Purpose",
        options=purposes,
        default=purposes,
    )
    ownerships = sorted(df["person_home_ownership"].unique().tolist())
    selected_ownerships = st.sidebar.multiselect(
        "Home Ownership",
        options=ownerships,
        default=ownerships,
    )
    prior_default = st.sidebar.radio(
        "Prior Default on File",
        options=["All", "Y", "N"],
        horizontal=True,
    )
    lti_range = st.sidebar.slider(
        "Loan-to-Income Ratio (LTI)",
        min_value=0.0,
        max_value=float(df["loan_percent_income"].max()),
        value=(0.0, float(df["loan_percent_income"].max())),
        step=0.05,
    )

    mask = (
        df["loan_grade"].isin(selected_grades)
        & df["income_bracket"].isin(selected_incomes)
        & df["loan_intent"].isin(selected_purposes)
        & df["person_home_ownership"].isin(selected_ownerships)
        & df["loan_percent_income"].between(lti_range[0], lti_range[1])
    )
    if prior_default != "All":
        mask &= df["cb_person_default_on_file"] == prior_default

    return df[mask].copy()


def main() -> None:
    df = load_clean_data()
    summary = load_eda_summary()
    baseline_rate = summary["portfolio"]["default_rate_pct"]

    st.title("Loan Default Risk Analysis Dashboard")
    st.caption(
        "Kaggle Credit Risk Dataset (32,408 cleaned loans) | "
        "SQL (MySQL 8.0 JOINs, CTEs, Window Functions) + Python (Pandas, Altair)"
    )

    filtered = render_sidebar(df)
    if filtered.empty:
        st.warning("No loans match your current filter selection. Adjust the sidebar filters.")
        return

    total_loans = len(filtered)
    default_count = int(filtered["loan_status"].sum())
    default_rate = round(filtered["loan_status"].mean() * 100, 2)
    rate_delta = round(default_rate - baseline_rate, 2)
    total_principal = filtered["loan_amnt"].sum()
    defaulted_principal = filtered.loc[filtered["loan_status"] == 1, "loan_amnt"].sum()
    avg_rate = filtered["loan_int_rate"].mean()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Filtered Loans", f"{total_loans:,}", f"{total_loans / len(df) * 100:.1f}% of portfolio")
    col2.metric(
        "Default Rate",
        f"{default_rate:.2f}%",
        f"{rate_delta:+.2f} pp vs baseline",
        delta_color="inverse",
    )
    col3.metric(
        "Defaulted Principal",
        f"${defaulted_principal / 1e6:.2f}M",
        f"{(defaulted_principal / total_principal * 100) if total_principal else 0:.1f}% of exposure",
        delta_color="inverse",
    )
    col4.metric("Avg Interest Rate", f"{avg_rate:.2f}%", f"{default_count:,} defaulted loans")

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Risk Visualizations", "SQL Analytics Explorer", "Business Insights", "Data Explorer"]
    )

    with tab1:
        c1, c2 = st.columns(2)

        with c1:
            grade_df = (
                filtered.groupby("loan_grade")
                .agg(
                    loans=("loan_status", "count"),
                    default_rate=("loan_status", lambda s: round(s.mean() * 100, 2)),
                    avg_int_rate=("loan_int_rate", lambda s: round(s.mean(), 2)),
                )
                .reset_index()
            )
            chart_grade = (
                alt.Chart(grade_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("loan_grade:N", sort=GRADE_ORDER, title="Credit Grade"),
                    y=alt.Y("default_rate:Q", title="Default Rate (%)"),
                    color=alt.Color(
                        "default_rate:Q",
                        scale=alt.Scale(scheme="yelloworangered"),
                        legend=None,
                    ),
                    tooltip=["loan_grade", "loans", "default_rate", "avg_int_rate"],
                )
                .properties(title="Default Rate by Credit Grade", height=320)
            )
            st.altair_chart(chart_grade, use_container_width=True)

        with c2:
            income_df = (
                filtered.groupby("income_bracket")
                .agg(
                    loans=("loan_status", "count"),
                    default_rate=("loan_status", lambda s: round(s.mean() * 100, 2)),
                    avg_lti=("loan_percent_income", lambda s: round(s.mean() * 100, 1)),
                )
                .reset_index()
            )
            chart_income = (
                alt.Chart(income_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("income_bracket:N", sort=INCOME_ORDER, title="Annual Income Bracket"),
                    y=alt.Y("default_rate:Q", title="Default Rate (%)"),
                    color=alt.condition(
                        alt.datum.default_rate > baseline_rate,
                        alt.value("#C0392B"),
                        alt.value("#2E86AB"),
                    ),
                    tooltip=["income_bracket", "loans", "default_rate", "avg_lti"],
                )
                .properties(title="Default Rate by Income Bracket", height=320)
            )
            st.altair_chart(chart_income, use_container_width=True)

        c3, c4 = st.columns(2)

        with c3:
            purpose_df = (
                filtered.groupby("loan_intent")
                .agg(
                    loans=("loan_status", "count"),
                    default_rate=("loan_status", lambda s: round(s.mean() * 100, 2)),
                    avg_loan=("loan_amnt", lambda s: round(s.mean(), 0)),
                )
                .reset_index()
            )
            chart_purpose = (
                alt.Chart(purpose_df)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    y=alt.Y("loan_intent:N", sort="-x", title="Loan Purpose"),
                    x=alt.X("default_rate:Q", title="Default Rate (%)"),
                    color=alt.condition(
                        alt.datum.default_rate > baseline_rate,
                        alt.value("#D35400"),
                        alt.value("#3B7A57"),
                    ),
                    tooltip=["loan_intent", "loans", "default_rate", "avg_loan"],
                )
                .properties(title="Default Rate by Loan Purpose", height=320)
            )
            st.altair_chart(chart_purpose, use_container_width=True)

        with c4:
            heat_df = (
                filtered.groupby(["loan_grade", "income_bracket"])
                .agg(
                    loans=("loan_status", "count"),
                    default_rate=("loan_status", lambda s: round(s.mean() * 100, 1)),
                )
                .reset_index()
            )
            heatmap = (
                alt.Chart(heat_df)
                .mark_rect()
                .encode(
                    x=alt.X("income_bracket:N", sort=INCOME_ORDER, title="Income Bracket"),
                    y=alt.Y("loan_grade:N", sort=GRADE_ORDER, title="Credit Grade"),
                    color=alt.Color(
                        "default_rate:Q",
                        scale=alt.Scale(scheme="yelloworangered"),
                        title="Default %",
                    ),
                    tooltip=["loan_grade", "income_bracket", "loans", "default_rate"],
                )
                .properties(title="Risk Heatmap: Credit Grade x Income Bracket", height=320)
            )
            st.altair_chart(heatmap, use_container_width=True)

    with tab2:
        st.subheader("Analytical SQL Queries (JOINs, CTEs & Window Functions)")
        st.caption(
            "Executed directly from sql/02_default_risk_analysis.sql against the normalized 4-table schema."
        )
        for item in run_sql_queries():
            with st.expander(item["title"], expanded=True):
                st.dataframe(item["df"], use_container_width=True, hide_index=True)
                with st.popover("View SQL Query"):
                    st.code(item["sql"], language="sql")

    with tab3:
        st.subheader("Key Business Insights")
        st.markdown(
            """
            1. **Grade C -> D Underwriting Cliff**: Default rates jump from **20.76%** in Grade C to **59.05%** in Grade D (**+38.29 pp**) and **98.44%** in Grade G. Grades D–G represent **15.08%** of volume yet cause **42.20%** of all defaults.
            2. **Low-Income Concentration**: Borrowers earning `< $50k` (`40.81%` of loans) drive **62.40%** of all defaults (`47.21%` for `< $30k` vs. `8.95%` for `$100k+`).
            3. **Under-Priced Loan Purpose Risk**: `DEBTCONSOLIDATION` (**28.68%**) and `MEDICAL` (**26.77%**) default at nearly double the rate of `VENTURE` (**14.86%**), despite nearly identical average interest rates (`10.95%–11.22%`).
            4. **30%+ Loan-to-Income Tipping Point**: Default rates surge to **65.56%** when LTI reaches `30%+`, generating **53.94%** of defaulted principal (`$41.50M`) from `13.16%` of loans.
            """
        )

        st.subheader("Data Cleaning Summary")
        cs = summary["cleaning_stats"]
        c_a, c_b, c_c, c_d = st.columns(4)
        c_a.metric("Raw Rows", f"{cs['raw_rows']:,}")
        c_b.metric("Duplicates Removed", f"{cs['duplicates_removed']:,}")
        c_c.metric(
            "Outliers Removed",
            f"{cs['age_outliers_removed'] + cs['emp_length_outliers_removed']:,}",
        )
        c_d.metric("Cleaned Rows", f"{cs['cleaned_rows']:,}")

    with tab4:
        st.subheader(f"Filtered Loan Records ({total_loans:,} rows)")
        st.dataframe(filtered.head(500), use_container_width=True, hide_index=True)
        st.download_button(
            label="Download Filtered Data (CSV)",
            data=filtered.to_csv(index=False).encode("utf-8"),
            file_name="filtered_credit_risk_loans.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
