"""Dry-run verification of analytical SQL queries against an in-memory SQLite mirror."""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pandas as pd

from load_to_mysql import CREDIT_GRADES, PURPOSE_CATEGORIES


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "credit_risk_cleaned.csv"
ANALYSIS_SQL_PATH = PROJECT_ROOT / "sql" / "02_default_risk_analysis.sql"


def main() -> None:
    df = pd.read_csv(CLEAN_DATA_PATH)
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

    borrower_rows = [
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
    ]
    cur.executemany(
        """INSERT INTO borrowers (
            person_age, person_income, income_bracket,
            person_home_ownership, person_emp_length,
            cb_person_default_on_file, cb_person_cred_hist_length
        ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        borrower_rows,
    )

    loan_rows = [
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
    ]
    cur.executemany(
        """INSERT INTO loans (
            borrower_id, grade_code, purpose_id,
            loan_amnt, loan_int_rate, loan_percent_income, loan_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        loan_rows,
    )
    conn.commit()

    raw_sql = ANALYSIS_SQL_PATH.read_text(encoding="utf-8")
    statements = []
    for raw_stmt in raw_sql.split(";"):
        non_comment_lines = [
            line for line in raw_stmt.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        if not non_comment_lines:
            continue
        if non_comment_lines[0].strip().upper().startswith("USE "):
            continue
        statements.append("\n".join(non_comment_lines))

    for idx, stmt in enumerate(statements, start=1):
        result_df = pd.read_sql_query(stmt, conn)
        print(f"\n=== SQL Query {idx} Output ({len(result_df)} rows) ===")
        print(result_df.to_string(index=False))

    conn.close()


if __name__ == "__main__":
    main()
