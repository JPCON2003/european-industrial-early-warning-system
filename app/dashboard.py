#!/usr/bin/env python3
"""
Aplikacja Streamlit dla European Industrial Early Warning System.
Uruchomienie lokalne: streamlit run app/dashboard.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

st.set_page_config(
    page_title="European Industrial Early Warning System",
    layout="wide",
)


@st.cache_data
def load_artifacts():
    live = pd.read_csv(REPORTS_DIR / "live_forecasts_latest.csv")
    hist = pd.read_csv(REPORTS_DIR / "historical_predictions_recent.csv")
    comp = pd.read_csv(REPORTS_DIR / "final_model_comparison.csv")
    coef = pd.read_csv(REPORTS_DIR / "final_coefficients_and_odds_ratios.csv")
    summary = json.loads((REPORTS_DIR / "final_evaluation_summary.json").read_text(encoding="utf-8"))
    return live, hist, comp, coef, summary


def main() -> None:
    live, hist, comp, coef, summary = load_artifacts()
    lv = summary["live_latest"]
    target_ym = lv["target_month"]
    gen_date = lv["generated_date"]

    st.title("European Industrial Early Warning System")
    st.caption(
        f"Monitorowanie ryzyka spadku produkcji przemysłowej (r/r) w 18 państwach UE i 24 działach NACE Rev. 2 "
        f"| Prognoza bieżąca: {target_ym} (aktualizacja: {gen_date}) | Źródła: Eurostat & KE DG ECFIN (CC BY 4.0)"
    )

    tab1, tab2, tab3 = st.tabs([
        f"Alerty bieżące ({target_ym})",
        "Analiza kraju i działu",
        "Ewaluacja modeli (A vs B)",
    ])

    with tab1:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Średnie ryzyko (UE-18)", f"{lv['mean_risk_model_b_pct']:.1f}%")
        c2.metric("Wysokie ryzyko (>=65%)", f"{lv['high_risk_ge65_count']} par")
        c3.metric("Umiarkowane (35-65%)", f"{lv['moderate_risk_35_65_count']} par")
        c4.metric("Niskie ryzyko (<35%)", f"{lv['low_risk_lt35_count']} par")

        st.subheader(f"Macierz ryzyka spadku produkcji: 18 państw x 24 działy NACE ({target_ym})")
        st.image(str(FIGURES_DIR / "live_alerts_latest_heatmap.png"))

        col_l, col_r = st.columns(2)
        with col_l:
            st.subheader("Top 15 najbardziej zagrożonych par (Model B)")
            st.dataframe(
                live[["country", "country_name_pl", "sector", "sector_name_pl", "prob_model_b_pct", "prob_model_a_pct", "ipi_carryover_pct", "industry_confidence"]].head(15),
                hide_index=True,
            )
        with col_r:
            st.subheader("Ranking państw wg średniego ryzyka spadku (%)")
            ctry_live = (
                live.groupby(["country", "country_name_pl"], as_index=False)
                .agg(
                    aktywne_branze=("sector", "count"),
                    srednie_ryzyko_pct=("prob_model_b_pct", "mean"),
                    wysokie_ryzyko=("prob_model_b_pct", lambda s: int((s >= 65).sum())),
                )
                .sort_values("srednie_ryzyko_pct", ascending=False)
            )
            ctry_live["srednie_ryzyko_pct"] = ctry_live["srednie_ryzyko_pct"].round(1)
            st.dataframe(ctry_live, hide_index=True)

        mfg_fig = FIGURES_DIR / "eda_production_levels_countries.png"
        if mfg_fig.exists():
            st.subheader("Poziom produkcji przemysłowej w głównych gospodarkach UE (2021 = 100)")
            st.image(str(mfg_fig))

    with tab2:
        countries_avail = sorted(live["country"].unique())
        col_sel1, col_sel2 = st.columns(2)
        sel_c = col_sel1.selectbox(
            "Państwo UE:",
            countries_avail,
            index=countries_avail.index("PL") if "PL" in countries_avail else 0,
            format_func=lambda x: f"{x} - {live.loc[live['country']==x, 'country_name_pl'].iloc[0]}",
        )
        secs_for_c = sorted(live[live["country"] == sel_c]["sector"].unique())
        sel_s = col_sel2.selectbox(
            "Dział NACE (dostępne dla wybranego państwa):",
            secs_for_c,
            format_func=lambda x: f"{x} - {live.loc[live['sector']==x, 'sector_name_pl'].iloc[0]}",
        )

        cur_row = live[(live["country"] == sel_c) & (live["sector"] == sel_s)].iloc[0]
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric(f"Prognoza Model B ({target_ym})", f"{cur_row['prob_model_b_pct']:.1f}%", delta=f"{cur_row['prob_diff_b_minus_a_pp']:+.1f} pp vs A")
        k2.metric("Prognoza Model A (IPI)", f"{cur_row['prob_model_a_pct']:.1f}%")
        k3.metric("Efekt bazy IPI", f"{cur_row['ipi_carryover_pct']:+.1f}%")
        k4.metric("PPI r/r", f"{cur_row['ppi_yoy']:+.1f}%")
        k5.metric("Koniunktura ICI", f"{cur_row['industry_confidence']:+.1f} pp")

        st.info(
            f"Klasa ryzyka: {cur_row['risk_tier']} | Horyzont: {cur_row['horizon_used']} | "
            f"Portfel zamówień Q2: {cur_row['order_books']:+.1f} pp | Oczekiwania produkcji Q5: {cur_row['production_expectations']:+.1f} pp"
        )

        sub_h = hist[(hist["country"] == sel_c) & (hist["sector"] == sel_s)].sort_values("date").copy()
        if "ipi_level_sca" in sub_h.columns and sub_h["ipi_level_sca"].notna().any():
            st.subheader(f"Poziom produkcji przemysłowej (indeks IPI, 2021 = 100): {sel_c} - {sel_s}")
            lvl_df = sub_h.set_index("date")[["ipi_level_sca"]].rename(columns={"ipi_level_sca": "Poziom IPI (2021=100)"})
            st.line_chart(lvl_df, height=280, color=["#1f2937"])

        st.subheader(f"Historia prognoz ryzyka spadku (od 2020 r.): {sel_c} - {sel_s}")
        chart_df = sub_h.set_index("date")[["prob_model_b_pct", "prob_model_a_pct"]].rename(
            columns={"prob_model_b_pct": "Ryzyko Model B (%)", "prob_model_a_pct": "Ryzyko Model A (%)"}
        )
        st.line_chart(chart_df, height=320, color=["#9e2a2b", "#6b7280"])

        with st.expander("Ostatnie 24 miesiące danych historycznych"):
            st.dataframe(sub_h.tail(24), hide_index=True)

    with tab3:
        st.subheader("Porównanie modeli na zbiorze testowym (od 2025 r., skalibrowane)")
        te_tbl = comp[(comp["regime"] == "test_2025_plus") & ((comp["calibrated"] == True) | (comp["model"] == "Naive_Persistence"))]
        st.dataframe(
            te_tbl[["horizon", "model", "accuracy_pct", "precision_pct", "recall_pct", "specificity_pct", "f1_pct", "roc_auc", "pr_auc", "log_loss", "brier_score", "ece_pp"]],
            hide_index=True,
        )
        st.image(str(FIGURES_DIR / "final_model_evaluation.png"))

        c_left, c_right = st.columns(2)
        with c_left:
            st.subheader("Ilorazy szans (Odds Ratios) - Model B (h=0)")
            st.image(str(FIGURES_DIR / "final_odds_ratios.png"))
        with c_right:
            st.subheader("Macierze pomyłek - Test (h=0)")
            st.image(str(FIGURES_DIR / "final_confusion_matrices.png"))

        st.subheader("Współczynniki, VIF i ilorazy szans (Model B pełny, h=0)")
        st.dataframe(
            coef[(coef["horizon"] == "nowcast_h0") & (coef["model"] == "Model_B_Full")],
            hide_index=True,
        )


if __name__ == "__main__":
    main()
