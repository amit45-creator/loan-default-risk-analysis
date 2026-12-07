-- ============================================================================
-- Loan Default Risk Analysis - MySQL 8.0 Relational Schema
-- Normalized 4-table schema supporting analytical JOINs, CTEs, and Window Functions
-- ============================================================================

CREATE DATABASE IF NOT EXISTS loan_risk_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE loan_risk_db;

DROP TABLE IF EXISTS loans;
DROP TABLE IF EXISTS borrowers;
DROP TABLE IF EXISTS credit_grades;
DROP TABLE IF EXISTS loan_purposes;

-- 1. Credit Grade Reference Dimension (A = Lowest Risk -> G = Highest Risk)
CREATE TABLE credit_grades (
    grade_code       CHAR(1)      PRIMARY KEY,
    grade_rank       TINYINT      NOT NULL UNIQUE,
    risk_tier_label  VARCHAR(30)  NOT NULL
) ENGINE=InnoDB;

-- 2. Loan Purpose Reference Dimension
CREATE TABLE loan_purposes (
    purpose_id        INT          AUTO_INCREMENT PRIMARY KEY,
    loan_intent       VARCHAR(30)  NOT NULL UNIQUE,
    purpose_category  VARCHAR(30)  NOT NULL
) ENGINE=InnoDB;

-- 3. Borrower Profile Table
CREATE TABLE borrowers (
    borrower_id                 INT            AUTO_INCREMENT PRIMARY KEY,
    person_age                  TINYINT        NOT NULL,
    person_income               INT            NOT NULL,
    income_bracket              VARCHAR(20)    NOT NULL,
    person_home_ownership       VARCHAR(15)    NOT NULL,
    person_emp_length           DECIMAL(5, 2)  NOT NULL,
    cb_person_default_on_file   CHAR(1)        NOT NULL,
    cb_person_cred_hist_length  TINYINT        NOT NULL,
    INDEX idx_borrower_income (income_bracket),
    INDEX idx_borrower_prior_default (cb_person_default_on_file)
) ENGINE=InnoDB;

-- 4. Fact Table: Issued Loans
CREATE TABLE loans (
    loan_id              INT            AUTO_INCREMENT PRIMARY KEY,
    borrower_id          INT            NOT NULL,
    grade_code           CHAR(1)        NOT NULL,
    purpose_id           INT            NOT NULL,
    loan_amnt            INT            NOT NULL,
    loan_int_rate        DECIMAL(5, 2)  NOT NULL,
    loan_percent_income  DECIMAL(5, 4)  NOT NULL,
    loan_status          TINYINT        NOT NULL COMMENT '0 = Non-Default (Paid), 1 = Default',
    CONSTRAINT fk_loans_borrower FOREIGN KEY (borrower_id) REFERENCES borrowers(borrower_id),
    CONSTRAINT fk_loans_grade    FOREIGN KEY (grade_code)  REFERENCES credit_grades(grade_code),
    CONSTRAINT fk_loans_purpose  FOREIGN KEY (purpose_id)  REFERENCES loan_purposes(purpose_id),
    INDEX idx_loan_status (loan_status),
    INDEX idx_loan_grade (grade_code),
    INDEX idx_loan_purpose (purpose_id)
) ENGINE=InnoDB;
