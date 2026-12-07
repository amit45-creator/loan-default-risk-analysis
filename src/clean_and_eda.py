"""Data cleaning, feature engineering, and exploratory data analysis."""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "credit_risk_dataset.csv"
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "credit_risk_cleaned.csv"
SUMMARY_JSON_PATH = PROJECT_ROOT / "data" / "processed" / "eda_summary.json"

GRADE_ORDER = ["A", "B", "C", "D", "E", "F", "G"]
INCOME_ORDER = ["< $30k", "$30k - $50k", "$50k - $75k", "$75k - $100k", "$100k+"]


def assign_income_bracket(income: float) -> str:
    """Bucket annual income into standardized analytical bands."""
    if income < 30_000:
        return "< $30k"
    if income < 50_000:
        return "$30k - $50k"
    if income < 75_000:
        return "$50k - $75k"
    if income < 100_000:
        return "$75k - $100k"
    return "$100k+"


def assign_lti_tier(lti: float) -> str:
    """Categorize loan-to-income ratio into risk tiers."""
    if lti < 0.10:
        return "< 10%"
    if lti < 0.20:
        return "10% - 20%"
    if lti < 0.30:
        return "20% - 30%"
    return "30%+"


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Clean raw credit-risk records and log data-quality actions."""
    raw_rows = len(df)
    missing_before = df.isna().sum().to_dict()
    duplicates_count = int(df.duplicated().sum())

    cleaned = df.drop_duplicates().copy()

    # Remove biologically/practically impossible age and employment-length outliers
    age_outliers = int((cleaned["person_age"] > 90).sum())
    cleaned = cleaned[cleaned["person_age"] <= 90].copy()

    emp_outliers = int((cleaned["person_emp_length"] > 60).sum())
    cleaned = cleaned[
        cleaned["person_emp_length"].isna() | (cleaned["person_emp_length"] <= 60)
    ].copy()

    # Domain-informed median imputation
    cleaned["person_emp_length"] = cleaned.groupby("person_home_ownership")[
        "person_emp_length"
    ].transform(lambda s: s.fillna(s.median()))

    cleaned["loan_int_rate"] = cleaned.groupby("loan_grade")[
        "loan_int_rate"
    ].transform(lambda s: s.fillna(s.median()))

    # Standardize engineered columns
    cleaned["income_bracket"] = cleaned["person_income"].apply(assign_income_bracket)
    cleaned["lti_tier"] = cleaned["loan_percent_income"].apply(assign_lti_tier)

    cleaning_stats = {
        "raw_rows": raw_rows,
        "duplicates_removed": duplicates_count,
        "age_outliers_removed": age_outliers,
        "emp_length_outliers_removed": emp_outliers,
        "cleaned_rows": len(cleaned),
        "missing_before": {k: int(v) for k, v in missing_before.items()},
        "missing_after": {k: int(v) for k, v in cleaned.isna().sum().items()},
    }
    return cleaned, cleaning_stats


def summarize_group(df: pd.DataFrame, col: str, order: list[str] | None = None) -> list[dict]:
    """Aggregate count, default rate, average loan size, and interest rate by segment."""
    grouped = (
        df.groupby(col, observed=False)
        .agg(
            total_loans=("loan_status", "count"),
            defaulted_loans=("loan_status", "sum"),
            default_rate_pct=("loan_status", lambda s: round(s.mean() * 100, 2)),
            avg_loan_amnt=("loan_amnt", lambda s: round(s.mean(), 2)),
            avg_int_rate_pct=("loan_int_rate", lambda s: round(s.mean(), 2)),
            avg_income=("person_income", lambda s: round(s.mean(), 0)),
            total_principal=("loan_amnt", "sum"),
            defaulted_principal=("loan_amnt", lambda s: int(s[df.loc[s.index, "loan_status"] == 1].sum())),
        )
        .reset_index()
    )
    if order:
        grouped[col] = pd.Categorical(grouped[col], categories=order, ordered=True)
        grouped = grouped.sort_values(col)
    else:
        grouped = grouped.sort_values("default_rate_pct", ascending=False)
    return grouped.to_dict(orient="records")


def main() -> None:
    raw_df = pd.read_csv(RAW_DATA_PATH)
    cleaned_df, cleaning_stats = clean_dataset(raw_df)

    CLEAN_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(CLEAN_DATA_PATH, index=False)

    portfolio_default_rate = round(float(cleaned_df["loan_status"].mean() * 100), 2)
    total_principal = int(cleaned_df["loan_amnt"].sum())
    defaulted_principal = int(
        cleaned_df.loc[cleaned_df["loan_status"] == 1, "loan_amnt"].sum()
    )

    summary = {
        "cleaning_stats": cleaning_stats,
        "portfolio": {
            "total_loans": int(len(cleaned_df)),
            "total_defaults": int(cleaned_df["loan_status"].sum()),
            "default_rate_pct": portfolio_default_rate,
            "avg_loan_amnt": round(float(cleaned_df["loan_amnt"].mean()), 2),
            "median_income": round(float(cleaned_df["person_income"].median()), 2),
            "avg_int_rate_pct": round(float(cleaned_df["loan_int_rate"].mean()), 2),
            "total_principal": total_principal,
            "defaulted_principal": defaulted_principal,
            "defaulted_principal_pct": round(defaulted_principal * 100 / total_principal, 2),
        },
        "by_grade": summarize_group(cleaned_df, "loan_grade", order=GRADE_ORDER),
        "by_income": summarize_group(cleaned_df, "income_bracket", order=INCOME_ORDER),
        "by_purpose": summarize_group(cleaned_df, "loan_intent"),
        "by_home_ownership": summarize_group(cleaned_df, "person_home_ownership"),
        "by_prior_default": summarize_group(cleaned_df, "cb_person_default_on_file"),
        "by_lti_tier": summarize_group(
            cleaned_df,
            "lti_tier",
            order=["< 10%", "10% - 20%", "20% - 30%", "30%+"],
        ),
    }

    with SUMMARY_JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== Cleaning Summary ===")
    print(json.dumps(cleaning_stats, indent=2))
    print(f"\nPortfolio Default Rate: {portfolio_default_rate}% ({summary['portfolio']['total_defaults']:,} / {summary['portfolio']['total_loans']:,})")
    print("\n=== Default Rate by Credit Grade ===")
    print(pd.DataFrame(summary["by_grade"]).to_string(index=False))
    print("\n=== Default Rate by Income Bracket ===")
    print(pd.DataFrame(summary["by_income"]).to_string(index=False))
    print("\n=== Default Rate by Loan Purpose ===")
    print(pd.DataFrame(summary["by_purpose"]).to_string(index=False))
    print("\n=== Default Rate by LTI Tier ===")
    print(pd.DataFrame(summary["by_lti_tier"]).to_string(index=False))


if __name__ == "__main__":
    main()
