#!/usr/bin/env python3
"""
Eksploracyjna analiza danych (EDA) panelu przemysłowego UE-18 (od 2005 r.).
Generuje statystyki opisowe, macierz korelacji, zestawienie okresów koniunkturalnych
oraz wykresy diagnostyczne w reports/figures/.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "panel_nowcast_h0.csv"
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

EDA_FEATURES = [
    "ipi_carryover_pct",
    "ipi_trend_3m_6m_pct",
    "ipi_mom",
    "ipi_yoy",
    "ipi_cv_6m_pct",
    "ipi_lag_1",
    "ipi_lag_3",
    "ipi_lag_12",
    "ipi_avg_3m",
    "ipi_avg_6m",
    "ipi_volatility_6m",
    "ppi_yoy",
    "ppi_mom",
    "industry_confidence",
    "industry_confidence_change",
    "production_expectations",
    "order_books",
    "country_industry_confidence",
]

CLEAN_CORR_FEATURES = [
    "y_decline_yoy",
    "ipi_carryover_pct",
    "ipi_trend_3m_6m_pct",
    "ipi_mom",
    "ipi_yoy",
    "ipi_cv_6m_pct",
    "ppi_yoy",
    "ppi_mom",
    "industry_confidence",
    "industry_confidence_change",
    "production_expectations",
    "order_books",
]

FEATURE_LABELS_PL = {
    "y_decline_yoy": "Spadek produkcji Y (0/1)",
    "ipi_carryover_pct": "Efekt bazy IPI (t-1 vs t-12, %)",
    "ipi_trend_3m_6m_pct": "Trend IPI (3m vs 6m, %)",
    "ipi_mom": "Dynamika IPI m/m (%)",
    "ipi_yoy": "Dynamika IPI r/r (%)",
    "ipi_cv_6m_pct": "Zmienność IPI 6m (CV %)",
    "ppi_yoy": "Ceny producentów PPI r/r (%)",
    "ppi_mom": "Ceny producentów PPI m/m (%)",
    "industry_confidence": "Koniunktura ICI (saldo pp)",
    "industry_confidence_change": "Zmiana ICI m/m (pp)",
    "production_expectations": "Oczekiwania produkcji Q5 (pp)",
    "order_books": "Portfel zamówień Q2 (pp)",
}


def compute_summary_stats(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    y0 = df[df["y_decline_yoy"] == 0]
    y1 = df[df["y_decline_yoy"] == 1]

    for col in EDA_FEATURES:
        s = df[col].dropna()
        s0 = y0[col].dropna()
        s1 = y1[col].dropna()
        pooled_sd = float(np.sqrt(0.5 * (s0.var() + s1.var()))) if (s0.var() + s1.var()) > 0 else 1.0
        cohen_d = float((s1.mean() - s0.mean()) / pooled_sd)
        corr_y = float(df[col].corr(df["y_decline_yoy"]))

        rows.append({
            "variable": col,
            "count": int(len(s)),
            "mean": round(float(s.mean()), 3),
            "std": round(float(s.std()), 3),
            "min": round(float(s.min()), 2),
            "p01": round(float(s.quantile(0.01)), 2),
            "p25": round(float(s.quantile(0.25)), 2),
            "median": round(float(s.median()), 2),
            "p75": round(float(s.quantile(0.75)), 2),
            "p99": round(float(s.quantile(0.99)), 2),
            "max": round(float(s.max()), 2),
            "mean_y0_growth": round(float(s0.mean()), 3),
            "mean_y1_decline": round(float(s1.mean()), 3),
            "cohen_d_y1_vs_y0": round(cohen_d, 3),
            "corr_with_y": round(corr_y, 4),
        })
    return pd.DataFrame(rows)


def compute_regime_table(df: pd.DataFrame) -> pd.DataFrame:
    max_yr = int(df["year"].max())
    regimes = [
        ("2005-2007 (wzrost przedkryzysowy)", 2005, 2007),
        ("2008-2009 (Globalny Kryzys Finansowy)", 2008, 2009),
        ("2010-2013 (kryzys strefy euro)", 2010, 2013),
        ("2014-2019 (stabilny wzrost UE)", 2014, 2019),
        ("2020-2021 (szok COVID-19 i odbicie)", 2020, 2021),
        ("2022-2024 (szok energetyczny / spowolnienie)", 2022, 2024),
        (f"2025-{max_yr} (zbiór testowy out-of-sample)", 2025, max_yr),
    ]
    rows = []
    for label, y_lo, y_hi in regimes:
        sub = df[(df["year"] >= y_lo) & (df["year"] <= y_hi)]
        rows.append({
            "regime": label,
            "n_obs": int(len(sub)),
            "y1_decline_share_pct": round(100.0 * float(sub["y_decline_yoy"].mean()), 2),
            "median_ipi_yoy_pct": round(float(sub["ipi_yoy"].median()), 2),
            "median_ipi_carryover_pct": round(float(sub["ipi_carryover_pct"].median()), 2),
            "median_ppi_yoy_pct": round(float(sub["ppi_yoy"].median()), 2),
            "mean_ici_sectoral": round(float(sub["industry_confidence"].mean()), 2),
            "mean_prod_exp_q5": round(float(sub["production_expectations"].mean()), 2),
            "mean_order_books_q2": round(float(sub["order_books"].mean()), 2),
        })
    return pd.DataFrame(rows)


def plot_correlation_matrix(corr_df: pd.DataFrame, output_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11.5, 9.5), dpi=200)
    vals = corr_df.values
    im = ax.imshow(vals, cmap="RdBu_r", vmin=-1.0, vmax=1.0)

    labels = [FEATURE_LABELS_PL.get(c, c) for c in corr_df.columns]
    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=40, ha="right", fontsize=8.5)
    ax.set_yticklabels(labels, fontsize=8.5)

    for i in range(vals.shape[0]):
        for j in range(vals.shape[1]):
            v = vals[i, j]
            col = "white" if abs(v) >= 0.55 else "#1A1A1A"
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7.6, color=col, fontweight="bold" if i == j or abs(v) >= 0.5 else "normal")

    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Współczynnik korelacji Pearsona (r)", fontsize=9)
    ax.set_title("Macierz korelacji cech oczyszczonych i zmiennej celu Y (od 2005 r.)", fontsize=12.5, fontweight="bold", pad=14)
    plt.tight_layout()
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def plot_feature_distributions(df: pd.DataFrame, output_path: Path) -> None:
    cols = [
        ("ipi_carryover_pct", "Efekt bazy IPI (t-1 vs t-12, %)", (-35, 35)),
        ("ipi_yoy", "Ostatnia dynamika IPI r/r (%)", (-35, 35)),
        ("ipi_trend_3m_6m_pct", "Krótkoterminowy trend IPI (3m vs 6m, %)", (-15, 15)),
        ("ppi_yoy", "Roczna dynamika cen producentów PPI (%)", (-20, 35)),
        ("industry_confidence", "Wskaźnik koniunktury podsektorowy ICI (pp)", (-60, 40)),
        ("order_books", "Ocena portfela zamówień Q2 (pp)", (-80, 40)),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(16, 8.8), dpi=200)
    y0 = df[df["y_decline_yoy"] == 0]
    y1 = df[df["y_decline_yoy"] == 1]

    for ax, (col, title, (lo, hi)) in zip(axes.flat, cols):
        bins = np.linspace(lo, hi, 42)
        s0 = y0[col].clip(lo, hi)
        s1 = y1[col].clip(lo, hi)
        ax.hist(s0, bins=bins, density=True, alpha=0.52, color="#3D8B5B", label=f"Y=0 wzrost (med.={y0[col].median():.1f})")
        ax.hist(s1, bins=bins, density=True, alpha=0.52, color="#9E2A2B", label=f"Y=1 spadek (med.={y1[col].median():.1f})")
        ax.axvline(y0[col].median(), color="#245C3A", linestyle="--", linewidth=1.4)
        ax.axvline(y1[col].median(), color="#6E1819", linestyle="--", linewidth=1.4)
        ax.set_title(title, fontsize=10.2, fontweight="bold")
        ax.set_ylabel("Gęstość", fontsize=8.5)
        ax.legend(fontsize=7.8, loc="upper right")
        ax.grid(alpha=0.25)

    fig.suptitle("Rozkłady kluczowych wskaźników dla miesięcy wzrostu (Y = 0) vs spadku produkcji (Y = 1)", fontsize=13, fontweight="bold", y=0.985)
    plt.tight_layout(rect=[0, 0, 1, 0.955])
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_macro_timeline(df: pd.DataFrame, output_path: Path) -> None:
    monthly = (
        df.groupby("date", as_index=False)
        .agg(
            y1_pct=("y_decline_yoy", lambda x: 100.0 * x.mean()),
            ici_mean=("industry_confidence", "mean"),
            ppi_median=("ppi_yoy", "median"),
            n_pairs=("y_decline_yoy", "count"),
        )
        .sort_values("date")
    )
    monthly["dt"] = pd.to_datetime(monthly["date"] + "-01")

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(15.5, 8.2), dpi=200, sharex=True)

    # Top panel: Share of declining country-sectors vs inverted ICI
    ax1.fill_between(monthly["dt"], 0, monthly["y1_pct"], color="#EF9A9A", alpha=0.55, label="Odsetek par (kraj–branża) ze spadkiem produkcji r/r (Y=1, %)")
    ax1.plot(monthly["dt"], monthly["y1_pct"], color="#B71C1C", linewidth=1.8)
    ax1.axhline(50.0, color="#455A64", linestyle="--", linewidth=0.9)
    ax1.set_ylim(0, 100)
    ax1.set_ylabel("Udział spadków Y = 1 (%)", color="#B71C1C", fontsize=9.5, fontweight="bold")
    ax1.grid(alpha=0.3)

    ax1_r = ax1.twinx()
    ax1_r.plot(monthly["dt"], -monthly["ici_mean"], color="#0D47A1", linewidth=2.0, linestyle="-", label="Odwrócony wskaźnik koniunktury (-ICI, prawa oś)")
    ax1_r.set_ylabel("Pesymizm firm: -ICI (punkty proc.)", color="#0D47A1", fontsize=9.5, fontweight="bold")

    max_dt_str = f"{df['date'].max()}-01"
    for s_dt, e_dt, lbl, col in [
        ("2008-06-01", "2009-12-01", "Kryzys 2008-09", "#FFE0B2"),
        ("2012-01-01", "2013-06-01", "Strefa euro 2012", "#FFF9C4"),
        ("2020-03-01", "2020-12-01", "COVID-19", "#FFCDD2"),
        ("2025-01-01", max_dt_str, "Zbiór testowy", "#E8F5E9"),
    ]:
        ax1.axvspan(pd.Timestamp(s_dt), pd.Timestamp(e_dt), color=col, alpha=0.32, zorder=0)
        ax1.text(pd.Timestamp(s_dt), 94, lbl, fontsize=7.8, fontweight="bold", color="#37474F")

    lines1, labs1 = ax1.get_legend_handles_labels()
    lines2, labs2 = ax1_r.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labs1 + labs2, loc="lower left", fontsize=8.3, framealpha=0.92)
    ax1.set_title("Cykliczność spadków produkcji przemysłowej w UE-18 a wskaźnik koniunktury (od 2005 r.)", fontsize=11.5, fontweight="bold")

    ax2.axhline(0.0, color="#455A64", linestyle="--", linewidth=0.9)
    ax2.fill_between(monthly["dt"], 0, monthly["ppi_median"], where=monthly["ppi_median"] >= 0, color="#80CBC4", alpha=0.55)
    ax2.fill_between(monthly["dt"], 0, monthly["ppi_median"], where=monthly["ppi_median"] < 0, color="#90CAF9", alpha=0.55)
    ax2.plot(monthly["dt"], monthly["ppi_median"], color="#00695C", linewidth=1.8, label="Mediana dynamiki cen producentów PPI r/r (%)")
    ax2.axvspan(pd.Timestamp("2025-01-01"), pd.Timestamp(max_dt_str), color="#E8F5E9", alpha=0.32, zorder=0)
    ax2.set_ylabel("Mediana PPI r/r (%)", fontsize=9.5, fontweight="bold")
    ax2.set_xlabel("Miesiąc kalendarzowy", fontsize=9.5)
    ax2.legend(loc="upper left", fontsize=8.5)
    ax2.grid(alpha=0.3)
    max_yr = int(df["year"].max())
    ax2.set_title(f"Presja kosztowa i cenowa w przemyśle UE: mediana PPI r/r (2005-{max_yr})", fontsize=11.5, fontweight="bold")

    plt.tight_layout()
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def plot_production_levels_countries(mfg_csv: Path, output_path: Path) -> None:
    """Wykres poziomu produkcji przemysłowej (sekcja C, 2021=100) dla głównych gospodarek UE."""
    if not mfg_csv.exists():
        return
    mfg = pd.read_csv(mfg_csv)
    mfg["dt"] = pd.to_datetime(mfg["date"] + "-01")
    max_yr = int(mfg["date"].str[:4].max())

    fig, ax = plt.subplots(figsize=(14.5, 6.2), dpi=200, facecolor="#FFFFFF")
    series_cfg = [
        ("PL", "Polska (PL)", "#3D8B5B", "-", 2.5),
        ("DE", "Niemcy (DE)", "#9E2A2B", "-", 2.5),
        ("EU27_2020", "Unia Europejska (UE-27)", "#111827", "--", 2.2),
        ("ES", "Hiszpania (ES)", "#B45309", "-", 1.7),
        ("FR", "Francja (FR)", "#2563EB", "-", 1.7),
        ("IT", "Włochy (IT)", "#7C3AED", "-", 1.7),
    ]
    ax.axhline(100.0, color="#6B7280", linestyle=":", linewidth=1.2, label="Poziom bazowy (2021 = 100)")
    for col, lbl, color, ls, lw in series_cfg:
        if col in mfg.columns:
            sub = mfg[["dt", col]].dropna()
            ax.plot(sub["dt"], sub[col], label=f"{lbl} (ost.: {sub[col].iloc[-1]:.1f})", color=color, linestyle=ls, linewidth=lw)

    ax.axvspan(pd.Timestamp("2020-03-01"), pd.Timestamp("2020-08-01"), color="#E5E7EB", alpha=0.55, label="COVID-19 (2020)")
    ax.set_ylabel("Indeks produkcji przemysłowej (2021 = 100, SCA)", fontsize=9.8, color="#374151")
    ax.set_xlabel("Miesiąc kalendarzowy", fontsize=9.5, color="#374151")
    ax.set_title(
        f"Poziom produkcji przemysłowej w głównych gospodarkach UE: przetwórstwo ogółem C (2015-{max_yr})",
        fontsize=12.0, fontweight="bold", color="#111827", pad=12,
    )
    ax.legend(loc="upper left", ncol=2, fontsize=8.6, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E7EB")
    ax.grid(color="#E5E7EB", alpha=0.85)
    plt.tight_layout()
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DATA_PATH)
    print(f"Loaded {len(df):,} rows for EDA ({df['date'].min()} .. {df['date'].max()})")

    stats_df = compute_summary_stats(df)
    stats_df.to_csv(REPORTS_DIR / "eda_summary_stats.csv", index=False, encoding="utf-8-sig")

    corr_df = df[CLEAN_CORR_FEATURES].corr().round(4)
    corr_df.to_csv(REPORTS_DIR / "eda_correlations.csv", encoding="utf-8-sig")

    regime_df = compute_regime_table(df)
    regime_df.to_csv(REPORTS_DIR / "eda_crisis_comparison.csv", index=False, encoding="utf-8-sig")

    plot_correlation_matrix(corr_df, FIGURES_DIR / "eda_correlation_matrix.png")
    plot_feature_distributions(df, FIGURES_DIR / "eda_feature_distributions_by_y.png")
    plot_macro_timeline(df, FIGURES_DIR / "eda_macro_regimes_timeline.png")
    plot_production_levels_countries(
        REPORTS_DIR / "production_levels_manufacturing_c.csv",
        FIGURES_DIR / "eda_production_levels_countries.png",
    )

    print("\nFeature separation (|Cohen's d| and correlation with Y):")
    print(stats_df[["variable", "mean_y0_growth", "mean_y1_decline", "cohen_d_y1_vs_y0", "corr_with_y"]].sort_values("corr_with_y").to_string(index=False))
    print("\nMacro regimes summary:")
    print(regime_df.to_string(index=False))


if __name__ == "__main__":
    main()
