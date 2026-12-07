-- ============================================================================
-- Loan Default Risk Analysis - MySQL 8.0 Analytical Queries
-- Demonstrates: Multi-table JOINs, CTEs, and Window Functions
-- ============================================================================

USE loan_risk_db;

-- ----------------------------------------------------------------------------
-- 1. Default Rate by Income Bracket (JOIN + CTE + Window Functions)
-- ----------------------------------------------------------------------------
WITH income_summary AS (
    SELECT
        b.income_bracket,
        CASE b.income_bracket
            WHEN '< $30k'      THEN 1
            WHEN '$30k - $50k' THEN 2
            WHEN '$50k - $75k' THEN 3
            WHEN '$75k - $100k' THEN 4
            ELSE 5
        END AS bracket_order,
        COUNT(*) AS total_loans,
        SUM(l.loan_status) AS defaulted_loans,
        ROUND(AVG(l.loan_status) * 100, 2) AS default_rate_pct,
        ROUND(AVG(l.loan_amnt), 2) AS avg_loan_amnt,
        ROUND(AVG(l.loan_percent_income) * 100, 2) AS avg_lti_pct
    FROM loans l
    INNER JOIN borrowers b ON l.borrower_id = b.borrower_id
    GROUP BY b.income_bracket
)
SELECT
    income_bracket,
    total_loans,
    defaulted_loans,
    default_rate_pct,
    ROUND(total_loans * 100.0 / SUM(total_loans) OVER (), 2) AS portfolio_share_pct,
    ROUND(defaulted_loans * 100.0 / SUM(defaulted_loans) OVER (), 2) AS share_of_total_defaults_pct,
    ROUND(
        default_rate_pct - (SUM(defaulted_loans) OVER () * 100.0 / SUM(total_loans) OVER ()),
        2
    ) AS variance_vs_portfolio_pp,
    RANK() OVER (ORDER BY default_rate_pct DESC) AS risk_rank
FROM income_summary
ORDER BY bracket_order;


-- ----------------------------------------------------------------------------
-- 2. Default Rate by Loan Purpose (JOIN + CTE + Window Functions)
-- ----------------------------------------------------------------------------
WITH purpose_metrics AS (
    SELECT
        lp.loan_intent,
        lp.purpose_category,
        COUNT(*) AS total_loans,
        SUM(l.loan_status) AS defaulted_loans,
        SUM(l.loan_amnt) AS total_principal_exposure,
        SUM(CASE WHEN l.loan_status = 1 THEN l.loan_amnt ELSE 0 END) AS defaulted_principal,
        ROUND(AVG(l.loan_status) * 100, 2) AS default_rate_pct,
        ROUND(AVG(l.loan_int_rate), 2) AS avg_interest_rate_pct,
        ROUND(AVG(b.person_income), 0) AS avg_borrower_income
    FROM loans l
    INNER JOIN loan_purposes lp ON l.purpose_id = lp.purpose_id
    INNER JOIN borrowers b ON l.borrower_id = b.borrower_id
    GROUP BY lp.loan_intent, lp.purpose_category
)
SELECT
    loan_intent,
    purpose_category,
    total_loans,
    defaulted_loans,
    default_rate_pct,
    avg_interest_rate_pct,
    avg_borrower_income,
    total_principal_exposure,
    defaulted_principal,
    ROUND(defaulted_principal * 100.0 / SUM(defaulted_principal) OVER (), 2) AS pct_of_defaulted_dollars,
    DENSE_RANK() OVER (ORDER BY default_rate_pct DESC) AS default_risk_rank
FROM purpose_metrics
ORDER BY default_rate_pct DESC;


-- ----------------------------------------------------------------------------
-- 3. Default Rate by Credit Grade (JOIN + CTE + Window Functions)
--    Tracks grade-over-grade risk step-ups and cumulative default concentration
-- ----------------------------------------------------------------------------
WITH grade_stats AS (
    SELECT
        cg.grade_code,
        cg.grade_rank,
        cg.risk_tier_label,
        COUNT(*) AS total_loans,
        SUM(l.loan_status) AS defaulted_loans,
        ROUND(AVG(l.loan_status) * 100, 2) AS default_rate_pct,
        ROUND(AVG(l.loan_int_rate), 2) AS avg_interest_rate_pct,
        ROUND(AVG(l.loan_amnt), 2) AS avg_loan_amnt
    FROM loans l
    INNER JOIN credit_grades cg ON l.grade_code = cg.grade_code
    GROUP BY cg.grade_code, cg.grade_rank, cg.risk_tier_label
)
SELECT
    grade_code,
    risk_tier_label,
    total_loans,
    defaulted_loans,
    default_rate_pct,
    avg_interest_rate_pct,
    avg_loan_amnt,
    ROUND(
        default_rate_pct - LAG(default_rate_pct) OVER (ORDER BY grade_rank),
        2
    ) AS step_up_vs_prev_grade_pp,
    ROUND(
        SUM(defaulted_loans) OVER (ORDER BY grade_rank ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        * 100.0 / SUM(defaulted_loans) OVER (),
        2
    ) AS cumulative_defaults_pct
FROM grade_stats
ORDER BY grade_rank;


-- ----------------------------------------------------------------------------
-- 4. Multi-Dimensional Risk Matrix: Top-Risk Purpose per Credit Grade
--    (4-Table JOIN + CTE + PARTITIONED Window Function)
-- ----------------------------------------------------------------------------
WITH grade_purpose_matrix AS (
    SELECT
        cg.grade_code,
        cg.grade_rank,
        lp.loan_intent,
        COUNT(*) AS total_loans,
        SUM(l.loan_status) AS defaulted_loans,
        ROUND(AVG(l.loan_status) * 100, 2) AS default_rate_pct,
        ROUND(AVG(b.person_income), 0) AS avg_income
    FROM loans l
    INNER JOIN credit_grades cg ON l.grade_code = cg.grade_code
    INNER JOIN loan_purposes lp ON l.purpose_id = lp.purpose_id
    INNER JOIN borrowers b ON l.borrower_id = b.borrower_id
    GROUP BY cg.grade_code, cg.grade_rank, lp.loan_intent
    HAVING COUNT(*) >= 10
),
ranked_purposes AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY grade_code
            ORDER BY default_rate_pct DESC, total_loans DESC
        ) AS risk_rank_within_grade
    FROM grade_purpose_matrix
)
SELECT
    grade_code,
    loan_intent AS highest_risk_purpose,
    total_loans,
    defaulted_loans,
    default_rate_pct,
    avg_income
FROM ranked_purposes
WHERE risk_rank_within_grade <= 2
ORDER BY grade_rank, risk_rank_within_grade;


-- ----------------------------------------------------------------------------
-- 5. Loan-to-Income Quartiles & Prior Default Impact (JOIN + CTE + NTILE)
-- ----------------------------------------------------------------------------
WITH lti_quartiles AS (
    SELECT
        l.loan_id,
        l.loan_status,
        l.loan_percent_income,
        b.cb_person_default_on_file,
        NTILE(4) OVER (ORDER BY l.loan_percent_income ASC) AS lti_quartile
    FROM loans l
    INNER JOIN borrowers b ON l.borrower_id = b.borrower_id
)
SELECT
    lti_quartile,
    cb_person_default_on_file AS prior_default_on_file,
    COUNT(*) AS total_loans,
    SUM(loan_status) AS defaulted_loans,
    ROUND(MIN(loan_percent_income) * 100, 1) AS min_lti_pct,
    ROUND(MAX(loan_percent_income) * 100, 1) AS max_lti_pct,
    ROUND(AVG(loan_status) * 100, 2) AS default_rate_pct
FROM lti_quartiles
GROUP BY lti_quartile, cb_person_default_on_file
ORDER BY lti_quartile, cb_person_default_on_file;
