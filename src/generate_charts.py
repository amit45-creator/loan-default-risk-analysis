"""Generate publication-quality exploratory and risk-segmentation charts."""

from __future__ import annotations

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd
import seaborn as sns


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "credit_risk_cleaned.csv"
CHARTS_DIR = PROJECT_ROOT / "charts"

GRADE_ORDER = ["A", "B", "C", "D", "E", "F", "G"]
INCOME_ORDER = ["< $30k", "$30k - $50k", "$50k - $75k", "$75k - $100k", "$100k+"]


def configure_style() -> None:
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update(
        {
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "axes.edgecolor": "#CCCCCC",
            "grid.color": "#E6E6E6",
            "font.family": "sans-serif",
            "text.parse_math": False,
        }
    )


def plot_default_by_grade(df: pd.DataFrame, portfolio_rate: float) -> None:
    stats = (
        df.groupby("loan_grade")
        .agg(
            total_loans=("loan_status", "count"),
            default_rate=("loan_status", lambda s: s.mean() * 100),
            avg_int_rate=("loan_int_rate", "mean"),
        )
        .reindex(GRADE_ORDER)
        .reset_index()
    )

    fig, ax1 = plt.subplots(figsize=(9.5, 5.5))
    palette = sns.color_palette("YlOrRd", n_colors=len(stats))
    bars = ax1.bar(
        stats["loan_grade"],
        stats["default_rate"],
        color=palette,
        edgecolor="#333333",
        linewidth=0.7,
        width=0.62,
        zorder=3,
    )

    ax1.axhline(
        portfolio_rate,
        color="#1F4E78",
        linestyle="--",
        linewidth=1.4,
        label=f"Portfolio Avg ({portfolio_rate:.1f}%)",
        zorder=4,
    )

    for bar, (_, row) in zip(bars, stats.iterrows()):
        height = bar.get_height()
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            height + 1.4,
            f"{height:.1f}%\n(n={int(row['total_loans']):,})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            fontweight="bold",
            color="#222222",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.88),
            zorder=6,
        )

    ax1.set_title("Loan Default Rate & Average Interest Rate by Credit Grade", pad=14)
    ax1.set_xlabel("Credit Grade (A = Highest Quality, G = Highest Risk)")
    ax1.set_ylabel("Default Rate (%)", color="#222222")
    ax1.set_ylim(0, max(stats["default_rate"]) * 1.18)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))

    ax2 = ax1.twinx()
    ax2.plot(
        stats["loan_grade"],
        stats["avg_int_rate"],
        color="#0B5394",
        marker="o",
        linewidth=2.2,
        markersize=6,
        label="Avg Interest Rate (%)",
        zorder=5,
    )
    ax2.set_ylabel("Average Interest Rate (%)", color="#0B5394")
    ax2.set_ylim(0, 26)
    ax2.grid(False)

    lines_1, labels_1 = ax1.get_legend_handles_labels()
    lines_2, labels_2 = ax2.get_legend_handles_labels()
    ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc="upper left", frameon=True)

    sns.despine(ax=ax1, right=False)
    plt.tight_layout()
    plt.savefig(CHARTS_DIR / "01_default_rate_by_grade.png")
    plt.close()


def plot_default_by_income(df: pd.DataFrame, portfolio_rate: float) -> None:
    stats = (
        df.groupby("income_bracket")
        .agg(
            total_loans=("loan_status", "count"),
            default_rate=("loan_status", lambda s: s.mean() * 100),
            avg_lti=("loan_percent_income", lambda s: s.mean() * 100),
        )
        .reindex(INCOME_ORDER)
        .reset_index()
    )

    fig, ax = plt.subplots(figsize=(9, 5.2))
    colors = ["#C0392B" if r > portfolio_rate else "#2E86AB" for r in stats["default_rate"]]
    bars = ax.bar(
        stats["income_bracket"],
        stats["default_rate"],
        color=colors,
        edgecolor="#333333",
        linewidth=0.7,
        width=0.58,
        zorder=3,
    )
    ax.axhline(
        portfolio_rate,
        color="#222222",
        linestyle="--",
        linewidth=1.4,
        label=f"Portfolio Avg ({portfolio_rate:.1f}%)",
        zorder=4,
    )

    for bar, (_, row) in zip(bars, stats.iterrows()):
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            h + 0.8,
            f"{h:.1f}%\n(n={int(row['total_loans']):,})",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
            color="#222222",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.88),
            zorder=6,
        )

    ax.set_title("Default Rate Across Annual Income Brackets", pad=14)
    ax.set_xlabel("Borrower Annual Income Bracket")
    ax.set_ylabel("Default Rate (%)")
    ax.set_ylim(0, max(stats["default_rate"]) * 1.22)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(loc="upper right", frameon=True)
    sns.despine()
    plt.tight_layout()
    plt.savefig(CHARTS_DIR / "02_default_rate_by_income.png")
    plt.close()


def plot_default_by_purpose(df: pd.DataFrame, portfolio_rate: float) -> None:
    stats = (
        df.groupby("loan_intent")
        .agg(
            total_loans=("loan_status", "count"),
            default_rate=("loan_status", lambda s: s.mean() * 100),
            avg_amnt=("loan_amnt", "mean"),
        )
        .sort_values("default_rate", ascending=True)
        .reset_index()
    )

    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    colors = ["#D35400" if r > portfolio_rate else "#3B7A57" for r in stats["default_rate"]]
    bars = ax.barh(
        stats["loan_intent"],
        stats["default_rate"],
        color=colors,
        edgecolor="#333333",
        linewidth=0.7,
        height=0.58,
        zorder=3,
    )
    ax.axvline(
        portfolio_rate,
        color="#222222",
        linestyle="--",
        linewidth=1.4,
        label=f"Portfolio Avg ({portfolio_rate:.1f}%)",
        zorder=4,
    )

    for bar, (_, row) in zip(bars, stats.iterrows()):
        w = bar.get_width()
        ax.text(
            w + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{w:.1f}%  (n={int(row['total_loans']):,}, avg=${row['avg_amnt']:,.0f})",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
            color="#222222",
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.88),
            zorder=6,
        )

    ax.set_title("Default Rate & Average Loan Size by Loan Purpose", pad=14)
    ax.set_xlabel("Default Rate (%)")
    ax.set_ylabel("Loan Purpose")
    ax.set_xlim(0, max(stats["default_rate"]) * 1.38)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.legend(loc="lower right", frameon=True)
    sns.despine()
    plt.tight_layout()
    plt.savefig(CHARTS_DIR / "03_default_rate_by_purpose.png")
    plt.close()


def plot_grade_income_heatmap(df: pd.DataFrame) -> None:
    pivot = (
        df.pivot_table(
            values="loan_status",
            index="loan_grade",
            columns="income_bracket",
            aggfunc=lambda s: s.mean() * 100,
        )
        .reindex(index=GRADE_ORDER, columns=INCOME_ORDER)
    )

    fig, ax = plt.subplots(figsize=(9.5, 5.8))
    sns.heatmap(
        pivot,
        annot=True,
        fmt=".1f",
        cmap="YlOrRd",
        linewidths=0.6,
        linecolor="#FFFFFF",
        cbar_kws={"label": "Default Rate (%)"},
        ax=ax,
    )
    ax.set_title("Default Rate (%) Heatmap: Credit Grade vs. Income Bracket", pad=14)
    ax.set_xlabel("Borrower Annual Income Bracket")
    ax.set_ylabel("Credit Grade")
    plt.tight_layout()
    plt.savefig(CHARTS_DIR / "04_grade_income_heatmap.png")
    plt.close()


def main() -> None:
    configure_style()
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(CLEAN_DATA_PATH)
    portfolio_rate = df["loan_status"].mean() * 100

    plot_default_by_grade(df, portfolio_rate)
    plot_default_by_income(df, portfolio_rate)
    plot_default_by_purpose(df, portfolio_rate)
    plot_grade_income_heatmap(df)
    print(f"Generated 4 charts in {CHARTS_DIR}")


if __name__ == "__main__":
    main()
