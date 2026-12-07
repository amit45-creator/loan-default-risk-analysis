"""Load cleaned credit-risk data into the normalized MySQL 8.0 schema."""

from __future__ import annotations

import os
from pathlib import Path
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "credit_risk_cleaned.csv"
SCHEMA_SQL_PATH = PROJECT_ROOT / "sql" / "01_schema.sql"

CREDIT_GRADES = [
    ("A", 1, "Prime / Lowest Risk"),
    ("B", 2, "Near-Prime / Low Risk"),
    ("C", 3, "Standard / Moderate Risk"),
    ("D", 4, "Subprime / Elevated Risk"),
    ("E", 5, "High Risk"),
    ("F", 6, "Very High Risk"),
    ("G", 7, "Severe Risk"),
]

PURPOSE_CATEGORIES = {
    "EDUCATION": "Human Capital",
    "MEDICAL": "Emergency / Health",
    "VENTURE": "Business / Investment",
    "PERSONAL": "Consumer / General",
    "DEBTCONSOLIDATION": "Debt Restructuring",
    "HOMEIMPROVEMENT": "Property / Asset",
}


def get_mysql_connection(database: str | None = None):
    """Connect to MySQL using environment variables."""
    try:
        import mysql.connector
    except ImportError as exc:
        raise SystemExit(
            "mysql-connector-python is required. Install dependencies with: "
            "pip install -r requirements.txt"
        ) from exc

    config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
    }
    if database:
        config["database"] = database
    return mysql.connector.connect(**config)


def initialize_schema(cursor) -> None:
    """Execute DDL statements from sql/01_schema.sql."""
    ddl_text = SCHEMA_SQL_PATH.read_text(encoding="utf-8")
    for statement in ddl_text.split(";"):
        stmt = statement.strip()
        if stmt:
            cursor.execute(stmt)


def load_data(batch_size: int = 2000) -> None:
    """Create schema and bulk-load normalized dimension and fact tables."""
    df = pd.read_csv(CLEAN_DATA_PATH)
    conn = get_mysql_connection()
    cursor = conn.cursor()

    try:
        initialize_schema(cursor)
        conn.commit()

        cursor.execute("USE loan_risk_db")

        # 1. Populate credit_grades
        cursor.executemany(
            "INSERT INTO credit_grades (grade_code, grade_rank, risk_tier_label) VALUES (%s, %s, %s)",
            CREDIT_GRADES,
        )

        # 2. Populate loan_purposes
        purposes = sorted(df["loan_intent"].unique())
        cursor.executemany(
            "INSERT INTO loan_purposes (loan_intent, purpose_category) VALUES (%s, %s)",
            [(p, PURPOSE_CATEGORIES.get(p, "Other")) for p in purposes],
        )
        cursor.execute("SELECT purpose_id, loan_intent FROM loan_purposes")
        purpose_map = {intent: pid for pid, intent in cursor.fetchall()}

        # 3. Populate borrowers and capture generated borrower_id sequentially
        borrower_rows = [
            (
                int(row.person_age),
                int(row.person_income),
                str(row.income_bracket),
                str(row.person_home_ownership),
                float(row.person_emp_length),
                str(row.cb_person_default_on_file),
                int(row.cb_person_cred_hist_length),
            )
            for row in df.itertuples(index=False)
        ]

        borrower_insert_sql = """
            INSERT INTO borrowers (
                person_age, person_income, income_bracket,
                person_home_ownership, person_emp_length,
                cb_person_default_on_file, cb_person_cred_hist_length
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        for start in range(0, len(borrower_rows), batch_size):
            cursor.executemany(borrower_insert_sql, borrower_rows[start : start + batch_size])

        cursor.execute("SELECT borrower_id FROM borrowers ORDER BY borrower_id ASC")
        borrower_ids = [row[0] for row in cursor.fetchall()]

        # 4. Populate loans fact table
        loan_rows = [
            (
                borrower_ids[idx],
                str(row.loan_grade),
                purpose_map[str(row.loan_intent)],
                int(row.loan_amnt),
                float(row.loan_int_rate),
                float(row.loan_percent_income),
                int(row.loan_status),
            )
            for idx, row in enumerate(df.itertuples(index=False))
        ]

        loan_insert_sql = """
            INSERT INTO loans (
                borrower_id, grade_code, purpose_id,
                loan_amnt, loan_int_rate, loan_percent_income, loan_status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        for start in range(0, len(loan_rows), batch_size):
            cursor.executemany(loan_insert_sql, loan_rows[start : start + batch_size])

        conn.commit()
        print(f"Successfully loaded {len(loan_rows):,} loans into MySQL database 'loan_risk_db'.")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    load_data()
