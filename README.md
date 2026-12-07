# Loan Default Risk Analysis (SQL + Python)

End-to-end credit-risk analytics project analyzing **32,581 consumer loan records** (32,408 cleaned) to identify the strongest drivers of borrower default across **credit grade**, **annual income**, **loan purpose**, and **loan-to-income (LTI) burden**.

The pipeline cleans and explores the dataset in **Pandas**, normalizes it into a **4-table MySQL 8.0 relational schema**, evaluates risk concentrations using **SQL JOINs, CTEs, and Window Functions**, and visualizes findings with **Matplotlib & Seaborn**.

---

## Key Business Insights

1. **The Grade C -> D Underwriting Cliff Drives Outsized Portfolio Losses**
   - Default rates rise gradually across prime/standard tiers—from **9.96%** (Grade A) to **16.32%** (Grade B) and **20.76%** (Grade C)—before jumping **+38.29 percentage points** to **59.05%** in Grade D and reaching **98.44%** in Grade G.
   - Grades **D–G** represent just **15.08%** of total loan volume (`4,887` of `32,408` loans) but generate **42.20%** of all defaults (`2,991` of `7,088`). Tightening DTI/LTI thresholds or requiring co-signers/collateral for Grade D+ originations would eliminate a disproportionate share of losses.

2. **Low-Income Borrowers (`< $50k`) Account for Over 62% of All Defaults**
   - Default risk drops monotonically as annual income rises: **47.21%** for `< $30k`, **28.21%** for `$30k - $50k`, **17.65%** for `$50k - $75k`, **10.96%** for `$75k - $100k`, and **8.95%** for `$100k+`.
   - Although borrowers earning under `$50k` take smaller loans on average (`$5,158` in `< $30k` vs. `$14,104` in `$100k+`), they represent **40.81%** of loan count while contributing **62.40%** of all defaults (`4,423` defaulted loans).

3. **Loan Purpose Risk Is Under-Priced in Interest Rates—Especially for Debt Consolidation & Medical Loans**
   - **Debt Consolidation (28.68%)**, **Medical (26.77%)**, and **Home Improvement (26.15%)** default at nearly **2x** the rate of **Venture (14.86%)** and **Education (17.26%)** loans.
   - Despite this 13.8-percentage-point spread in default rate between Debt Consolidation and Venture, average interest rates across purposes remain nearly identical (**10.95%–11.22%**), meaning pricing captures credit grade well but fails to price purpose-specific distress. In Grades **D–G**, Debt Consolidation defaults hit **92.81%–100.00%**.

4. **A 30%+ Loan-to-Income (LTI) Ratio Acts as a Severe Affordability Tipping Point**
   - Loans consuming `< 10%`, `10% - 20%`, and `20% - 30%` of annual income show manageable default rates of **11.59%**, **14.74%**, and **20.98%**, respectively.
   - Once LTI crosses **30%+**, the default rate surges to **65.56%**. This top-burden segment is only **13.16%** of loans (`4,266` loans) yet accounts for **53.94% of total defaulted principal** (`$41.50M` out of `$76.93M`). Capping LTI at `<= 25%–30%` for applicants with prior defaults on file (who default at **59.35%** in the top LTI quartile vs. **41.67%** without prior defaults) offers immediate loss reduction.

---

## Visual Overview

### 1. Default Rate & Average Interest Rate by Credit Grade
![Default Rate by Credit Grade](charts/01_default_rate_by_grade.png)

### 2. Default Rate Across Annual Income Brackets
![Default Rate by Income Bracket](charts/02_default_rate_by_income.png)

### 3. Default Rate & Average Loan Size by Loan Purpose
![Default Rate by Loan Purpose](charts/03_default_rate_by_purpose.png)

### 4. Risk Heatmap: Credit Grade vs. Income Bracket
![Credit Grade vs Income Heatmap](charts/04_grade_income_heatmap.png)

---

## Project Architecture

```text
loan-default-risk-analysis/
├── charts/
│   ├── 01_default_rate_by_grade.png
│   ├── 02_default_rate_by_income.png
│   ├── 03_default_rate_by_purpose.png
│   └── 04_grade_income_heatmap.png
├── data/
│   ├── raw/
│   │   └── credit_risk_dataset.csv          # Raw Kaggle Credit Risk dataset (32,581 rows)
│   └── processed/
│       ├── credit_risk_cleaned.csv          # Cleaned & feature-engineered dataset (32,408 rows)
│       └── eda_summary.json                 # Exact computed portfolio & segment metrics
├── sql/
│   ├── 01_schema.sql                        # Normalized 4-table MySQL 8.0 DDL
│   └── 02_default_risk_analysis.sql         # Analytical queries (JOINs, CTEs, Window Functions)
├── src/
│   ├── clean_and_eda.py                     # Pandas cleaning, imputation, outlier removal & EDA
│   ├── generate_charts.py                   # Matplotlib/Seaborn visualization pipeline
│   ├── load_to_mysql.py                     # MySQL 8.0 schema initializer & bulk loader
│   └── verify_sql_queries.py                # Local SQLite dry-run test of analytical SQL queries
├── app.py                                   # Interactive Streamlit risk analytics dashboard
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Data Cleaning & Normalization Summary

- **Dataset**: Public Kaggle Credit Risk Dataset (`credit_risk_dataset.csv`, **32,581** rows, 12 columns).
- **Deduplication & Outlier Filtering**:
  - Removed **165** exact duplicate records.
  - Removed **6** records with impossible borrower age (`> 90`, up to age `144`).
  - Removed **2** records with impossible employment length (`> 60` years, `123` years).
- **Missing Value Imputation**:
  - `person_emp_length` (**895** nulls): imputed using median employment length grouped by `person_home_ownership`.
  - `loan_int_rate` (**3,116** nulls): imputed using median interest rate grouped by `loan_grade`.
- **Resulting Clean Dataset**: **32,408** rows, **0** missing values, overall portfolio default rate **21.87%** (`7,088` defaults; `$76.93M` defaulted principal out of `$310.88M` total principal).

---

## MySQL Database & Analytical SQL

The MySQL schema ([`sql/01_schema.sql`](sql/01_schema.sql)) models the cleaned dataset across four relational tables:
- `credit_grades` (`grade_code` PK, `grade_rank`, `risk_tier_label`)
- `loan_purposes` (`purpose_id` PK, `loan_intent`, `purpose_category`)
- `borrowers` (`borrower_id` PK, demographics, income bracket, prior default flag)
- `loans` (`loan_id` PK, foreign keys to `borrowers`, `credit_grades`, `loan_purposes`, loan amount, rate, LTI, status)

[`sql/02_default_risk_analysis.sql`](sql/02_default_risk_analysis.sql) includes five production queries using **multi-table JOINs, CTEs (`WITH`), and Window Functions** (`SUM() OVER`, `LAG()`, `RANK()`, `DENSE_RANK()`, `ROW_NUMBER()`, `NTILE(4)`):
1. Default rate, portfolio share, and variance vs. portfolio average by **income bracket**
2. Default rate, principal exposure, and share of defaulted dollars by **loan purpose**
3. Grade-by-grade **default rate step-ups** (`LAG`) and **cumulative default concentration** (`SUM() OVER`)
4. **4-table JOIN** risk matrix ranking the highest-default loan purposes within each credit grade
5. **LTI quartile (`NTILE(4)`)** segmented by prior default history

---

## How to Run Locally

1. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Run Pandas data cleaning, EDA, and chart generation**:
   ```bash
   python src/clean_and_eda.py
   python src/generate_charts.py
   ```

3. **Launch the interactive Streamlit dashboard**:
   ```bash
   streamlit run app.py
   ```

4. **Verify analytical SQL queries locally (zero-config SQLite dry run)**:
   ```bash
   python src/verify_sql_queries.py
   ```

5. **Load into MySQL 8.0 and run the SQL analysis**:
   Set your MySQL credentials (matching `.env.example`):
   ```powershell
   $env:MYSQL_HOST="localhost"
   $env:MYSQL_PORT="3306"
   $env:MYSQL_USER="root"
   $env:MYSQL_PASSWORD="your_mysql_password"
   python src/load_to_mysql.py
   ```
   Then run [`sql/02_default_risk_analysis.sql`](sql/02_default_risk_analysis.sql) in MySQL Workbench or `mysql` CLI:
   ```bash
   mysql -u root -p < sql/02_default_risk_analysis.sql
   ```
