#!/usr/bin/env python3
"""
Trening finalnych modeli regresji logistycznej (niski VIF), kalibracja Platta
na zbiorze walidacyjnym (2023-2024), ewaluacja out-of-sample i generowanie
bieżących alertów wczesnego ostrzegania dla najnowszego miesiąca.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_backtest import (
    APPROVED_COUNTRIES,
    ExactLogisticRegression,
    FeatureEncoder,
    NACE24,
    calibration_bins,
    compute_all_metrics,
    compute_vif,
    fit_and_predict_naive,
    month_cluster_bootstrap_diff,
    roc_auc_exact,
    roc_curve_points,
    sigmoid,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

# Final clean, dimensionless, low-VIF (all VIF < 3) feature specifications
MODEL_A_CLEAN = [
    "ipi_carryover_pct",
    "ipi_trend_3m_6m_pct",
    "ipi_mom",
    "ipi_yoy",
    "ipi_cv_6m_pct",
]
MODEL_B_CORE_CLEAN = MODEL_A_CLEAN + [
    "ppi_yoy",
    "industry_confidence",
]
MODEL_B_FULL_CLEAN = MODEL_A_CLEAN + [
    "ppi_yoy",
    "ppi_mom",
    "industry_confidence_change",
    "production_expectations",
    "order_books",
]
MODEL_B_COUNTRY_CLEAN = MODEL_A_CLEAN + [
    "ppi_yoy",
    "ppi_mom",
    "country_industry_confidence_change",
    "country_production_expectations",
    "country_order_books",
]

COUNTRY_PL = {
    "AT": "Austria", "BE": "Belgia", "BG": "Bułgaria", "CZ": "Czechy",
    "DK": "Dania", "FI": "Finlandia", "FR": "Francja", "EL": "Grecja",
    "ES": "Hiszpania", "NL": "Holandia", "LT": "Litwa", "DE": "Niemcy",
    "PL": "Polska", "PT": "Portugalia", "RO": "Rumunia", "SE": "Szwecja",
    "HU": "Węgry", "IT": "Włochy",
}

NACE_PL = {
    "C10": "Artykuły spożywcze", "C11": "Napoje", "C12": "Wyroby tytoniowe",
    "C13": "Tekstylia", "C14": "Odzież", "C15": "Skóry i obuwie",
    "C16": "Przemysł drzewny", "C17": "Papier", "C18": "Poligrafia",
    "C19": "Koks i rafinacja ropy", "C20": "Chemikalia", "C21": "Farmaceutyki",
    "C22": "Guma i tworzywa", "C23": "Surowce niemetaliczne", "C24": "Produkcja metali",
    "C25": "Wyroby metalowe", "C26": "Elektronika i komputery", "C27": "Urządzenia elektryczne",
    "C28": "Maszyny i urządzenia", "C29": "Pojazdy samochodowe", "C30": "Pozostały transp.",
    "C31": "Meble", "C32": "Pozostała produkcja", "C33": "Naprawa maszyn",
}

VAR_LABELS_PL = {
    "ipi_carryover_pct": "Efekt bazy IPI (t-k vs t-12, %)",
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


# Platt Calibration (fitted on validation split only)

class PlattCalibrator:
    """Two-parameter logistic recalibrator: p_cal = sigmoid(a * logit(p_raw) + b)."""

    def __init__(self) -> None:
        self.a_: float = 1.0
        self.b_: float = 0.0

    @staticmethod
    def _logit(p: np.ndarray) -> np.ndarray:
        pc = np.clip(p, 1e-6, 1.0 - 1e-6)
        return np.log(pc / (1.0 - pc))

    def fit(self, p_val: np.ndarray, y_val: np.ndarray) -> "PlattCalibrator":
        z = self._logit(p_val)
        X = np.column_stack([np.ones_like(z), z])
        m = ExactLogisticRegression(l2_penalty=1e-6).fit(X, y_val.astype(np.float64))
        assert m.beta_ is not None
        self.b_ = float(m.beta_[0])
        self.a_ = float(m.beta_[1])
        return self

    def transform(self, p_raw: np.ndarray) -> np.ndarray:
        return sigmoid(self.a_ * self._logit(p_raw) + self.b_)


def fit_logit_clean(
    train_df: pd.DataFrame,
    num_cols: list[str],
    clip_z: float = 6.0,
) -> tuple[ExactLogisticRegression, FeatureEncoder]:
    enc = FeatureEncoder(num_cols, clip_z=clip_z).fit(train_df)
    X_tr = enc.transform(train_df)
    y_tr = train_df["y_decline_yoy"].to_numpy(dtype=np.float64)
    mod = ExactLogisticRegression(l2_penalty=1e-6).fit(X_tr, y_tr)
    return mod, enc


def risk_tier(prob_pct: float) -> str:
    if prob_pct >= 65.0:
        return "Wysokie ryzyko (>=65%)"
    if prob_pct >= 35.0:
        return "Umiarkowane (35–65%)"
    return "Niskie ryzyko (<35%)"


# Horizon Evaluation Engine

def evaluate_horizon(horizon: str, csv_path: Path) -> dict[str, Any]:
    df = pd.read_csv(csv_path)
    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    specs = {
        "Model_A": MODEL_A_CLEAN,
        "Model_B_Core": MODEL_B_CORE_CLEAN,
        "Model_B_Full": MODEL_B_FULL_CLEAN,
        "Model_B_CountryBCS": MODEL_B_COUNTRY_CLEAN,
    }

    y_val = val_df["y_decline_yoy"].to_numpy()
    y_test = test_df["y_decline_yoy"].to_numpy()

    comp_rows = []
    probs_test_raw: dict[str, np.ndarray] = {}
    probs_test_cal: dict[str, np.ndarray] = {}
    models_tr: dict[str, tuple[ExactLogisticRegression, FeatureEncoder]] = {}
    calibrators: dict[str, PlattCalibrator] = {}

    # Naive baseline
    p_val_naive = fit_and_predict_naive(train_df, val_df)
    p_te_naive = fit_and_predict_naive(train_df, test_df)
    probs_test_raw["Naive_Persistence"] = p_te_naive
    probs_test_cal["Naive_Persistence"] = p_te_naive
    comp_rows.append({"horizon": horizon, "regime": "val_2023_2024", "model": "Naive_Persistence", "calibrated": False, **compute_all_metrics(y_val, p_val_naive)})
    comp_rows.append({"horizon": horizon, "regime": "test_2025_plus", "model": "Naive_Persistence", "calibrated": False, **compute_all_metrics(y_test, p_te_naive)})

    for m_name, cols in specs.items():
        mod, enc = fit_logit_clean(train_df, cols)
        models_tr[m_name] = (mod, enc)

        p_val_raw = mod.predict_proba(enc.transform(val_df))
        p_te_raw = mod.predict_proba(enc.transform(test_df))
        cal = PlattCalibrator().fit(p_val_raw, y_val)
        calibrators[m_name] = cal
        p_val_cal = cal.transform(p_val_raw)
        p_te_cal = cal.transform(p_te_raw)

        probs_test_raw[m_name] = p_te_raw
        probs_test_cal[m_name] = p_te_cal

        comp_rows.append({"horizon": horizon, "regime": "val_2023_2024", "model": m_name, "calibrated": False, **compute_all_metrics(y_val, p_val_raw)})
        comp_rows.append({"horizon": horizon, "regime": "val_2023_2024", "model": m_name, "calibrated": True, **compute_all_metrics(y_val, p_val_cal)})
        comp_rows.append({"horizon": horizon, "regime": "test_2025_plus", "model": m_name, "calibrated": False, **compute_all_metrics(y_test, p_te_raw)})
        comp_rows.append({"horizon": horizon, "regime": "test_2025_plus", "model": m_name, "calibrated": True, **compute_all_metrics(y_test, p_te_cal)})

    # Expanding-window walk-forward (from 2015) with rolling out-of-sample Platt calibration
    wf_rows = []
    wf_y_list = []
    wf_date_list = []
    wf_probs: dict[str, list[np.ndarray]] = {k: [] for k in ["Naive_Persistence", "Model_A", "Model_B_Core", "Model_B_Full", "Model_B_CountryBCS"]}
    hist_preds_frames = []

    max_year = int(df["year"].max())
    for yr in range(2015, max_year + 1):
        tr_wf = df[df["year"] < yr]
        ev_wf = df[df["year"] == yr].copy()
        y_w = ev_wf["y_decline_yoy"].to_numpy()
        wf_y_list.append(y_w)
        wf_date_list.append(ev_wf["date"].to_numpy())

        pn = fit_and_predict_naive(tr_wf, ev_wf)
        wf_probs["Naive_Persistence"].append(pn)
        wf_rows.append({"horizon": horizon, "year": yr, "model": "Naive_Persistence", **compute_all_metrics(y_w, pn)})

        yr_pred_map = {}
        for m_name, cols in specs.items():
            # Fit on years < yr-1, calibrate on year yr-1 (out-of-sample), then refit on < yr
            tr_inner = df[df["year"] < yr - 1]
            cal_inner = df[df["year"] == yr - 1]
            m_in, e_in = fit_logit_clean(tr_inner, cols)
            p_cal_in = m_in.predict_proba(e_in.transform(cal_inner))
            cal_wf = PlattCalibrator().fit(p_cal_in, cal_inner["y_decline_yoy"].to_numpy())

            m_full, e_full = fit_logit_clean(tr_wf, cols)
            p_w = cal_wf.transform(m_full.predict_proba(e_full.transform(ev_wf)))
            wf_probs[m_name].append(p_w)
            yr_pred_map[m_name] = p_w
            wf_rows.append({"horizon": horizon, "year": yr, "model": m_name, **compute_all_metrics(y_w, p_w)})

        if horizon == "nowcast_h0" and yr >= 2020:
            ev_wf["prob_model_a_pct"] = np.round(100.0 * yr_pred_map["Model_A"], 2)
            ev_wf["prob_model_b_pct"] = np.round(100.0 * yr_pred_map["Model_B_Full"], 2)
            hist_preds_frames.append(ev_wf[[
                "country", "sector", "date", "year", "month", "y_decline_yoy",
                "target_ipi_yoy_pct", "ipi_level_sca", "ipi_carryover_pct", "ipi_yoy", "ppi_yoy",
                "industry_confidence", "production_expectations", "order_books",
                "prob_model_a_pct", "prob_model_b_pct",
            ]])

    y_wf_all = np.concatenate(wf_y_list)
    dates_wf_all = np.concatenate(wf_date_list)
    wf_cat = {k: np.concatenate(v) for k, v in wf_probs.items()}
    for m_name, p_cat in wf_cat.items():
        comp_rows.append({"horizon": horizon, "regime": "walk_forward_2015_plus", "model": m_name, "calibrated": m_name != "Naive_Persistence", **compute_all_metrics(y_wf_all, p_cat)})

    # Statistical tests (LRT + month-clustered paired bootstrap)
    ll_a = models_tr["Model_A"][0].loglik_
    ll_b_core = models_tr["Model_B_Core"][0].loglik_
    ll_b_full = models_tr["Model_B_Full"][0].loglik_
    lrt_core = round(2.0 * (ll_b_core - ll_a), 2)
    lrt_full = round(2.0 * (ll_b_full - ll_a), 2)

    dates_te = test_df["date"].to_numpy()
    boot_te_b_vs_a = month_cluster_bootstrap_diff(dates_te, y_test, probs_test_cal["Model_A"], probs_test_cal["Model_B_Full"])
    boot_te_b_vs_ctry = month_cluster_bootstrap_diff(dates_te, y_test, probs_test_cal["Model_B_CountryBCS"], probs_test_cal["Model_B_Full"])
    boot_te_b_vs_naive = month_cluster_bootstrap_diff(dates_te, y_test, probs_test_cal["Naive_Persistence"], probs_test_cal["Model_B_Full"])
    boot_wf_b_vs_a = month_cluster_bootstrap_diff(dates_wf_all, y_wf_all, wf_cat["Model_A"], wf_cat["Model_B_Full"])

    # Coefficients, VIF & Odds Ratios with 95% CI
    coef_rows = []
    for m_name in ["Model_A", "Model_B_Core", "Model_B_Full"]:
        cols = specs[m_name]
        vifs = compute_vif(train_df, cols)
        mod, enc = models_tr[m_name]
        assert mod.beta_ is not None and mod.cov_ is not None and enc.stds_ is not None
        se = np.sqrt(np.maximum(np.diag(mod.cov_), 1e-18))
        for idx, cname in enumerate(enc.col_names_):
            if idx == 0 or cname in enc.num_cols:
                b = float(mod.beta_[idx])
                s = float(se[idx])
                z = b / s
                pval = math.erfc(abs(z) / math.sqrt(2.0))
                or_sd = math.exp(np.clip(b, -20, 20))
                or_lo = math.exp(np.clip(b - 1.96 * s, -20, 20))
                or_hi = math.exp(np.clip(b + 1.96 * s, -20, 20))
                raw_sd = float(enc.stds_[idx - 1]) if idx > 0 else 1.0
                b_raw = b / raw_sd if idx > 0 else b
                or_1u = math.exp(np.clip(b_raw, -20, 20)) if idx > 0 else np.nan
                coef_rows.append({
                    "horizon": horizon,
                    "model": m_name,
                    "variable": cname,
                    "label_pl": VAR_LABELS_PL.get(cname, "Wyraz wolny (Intercept)"),
                    "vif_train": vifs.get(cname, np.nan),
                    "beta_std": round(b, 4),
                    "se_std": round(s, 4),
                    "z_stat": round(z, 2),
                    "p_value": float(f"{pval:.3e}"),
                    "odds_ratio_1sd": round(or_sd, 4),
                    "or_1sd_ci95_lo": round(or_lo, 4),
                    "or_1sd_ci95_hi": round(or_hi, 4),
                    "beta_raw_unit": round(b_raw, 5),
                    "odds_ratio_1unit": round(or_1u, 4) if idx > 0 else np.nan,
                })

    # Calibration tables (raw vs calibrated on test split)
    cal_raw_df, ece_raw = calibration_bins(y_test, probs_test_raw["Model_B_Full"], n_bins=10)
    cal_cal_df, ece_cal = calibration_bins(y_test, probs_test_cal["Model_B_Full"], n_bins=10)
    cal_raw_df.insert(0, "stage", "raw_logit")
    cal_raw_df.insert(0, "horizon", horizon)
    cal_cal_df.insert(0, "stage", "platt_calibrated")
    cal_cal_df.insert(0, "horizon", horizon)
    cal_combined = pd.concat([cal_raw_df, cal_cal_df], ignore_index=True)

    # Per-country & per-sector test metrics (calibrated)
    te_ev = test_df[["country", "sector", "y_decline_yoy"]].copy()
    te_ev["p_naive"] = probs_test_cal["Naive_Persistence"]
    te_ev["p_a"] = probs_test_cal["Model_A"]
    te_ev["p_b"] = probs_test_cal["Model_B_Full"]

    ctry_rows = []
    for c, grp in te_ev.groupby("country"):
        yt = grp["y_decline_yoy"].to_numpy()
        mn = compute_all_metrics(yt, grp["p_naive"].to_numpy())
        ma = compute_all_metrics(yt, grp["p_a"].to_numpy())
        mb = compute_all_metrics(yt, grp["p_b"].to_numpy())
        ctry_rows.append({
            "horizon": horizon, "country": c, "country_name_pl": COUNTRY_PL[c],
            "test_obs": len(grp), "y1_rate_pct": mb["y1_rate_pct"],
            "naive_acc_pct": mn["accuracy_pct"], "model_a_acc_pct": ma["accuracy_pct"], "model_b_acc_pct": mb["accuracy_pct"],
            "model_a_roc_auc": ma["roc_auc"], "model_b_roc_auc": mb["roc_auc"],
            "delta_auc_b_minus_a": round(mb["roc_auc"] - ma["roc_auc"], 4),
            "model_b_brier": mb["brier_score"], "model_b_ece_pp": mb["ece_pp"],
        })

    sec_rows = []
    for s, grp in te_ev.groupby("sector"):
        yt = grp["y_decline_yoy"].to_numpy()
        ma = compute_all_metrics(yt, grp["p_a"].to_numpy())
        mb = compute_all_metrics(yt, grp["p_b"].to_numpy())
        sec_rows.append({
            "horizon": horizon, "sector": s, "sector_name_pl": NACE_PL[s],
            "test_obs": len(grp), "y1_rate_pct": mb["y1_rate_pct"],
            "model_a_acc_pct": ma["accuracy_pct"], "model_b_acc_pct": mb["accuracy_pct"],
            "model_a_roc_auc": ma["roc_auc"], "model_b_roc_auc": mb["roc_auc"],
            "delta_auc_b_minus_a": round(mb["roc_auc"] - ma["roc_auc"], 4),
            "model_b_brier": mb["brier_score"],
        })

    # Deployment models trained on full history with Platt calibration from 2023 onward
    deploy_models = {}
    for m_name in ["Model_A", "Model_B_Full"]:
        m_dep, e_dep = fit_logit_clean(df, specs[m_name])
        oof_23_plus = df[df["year"] >= 2023]
        p_oof_raw = models_tr[m_name][0].predict_proba(models_tr[m_name][1].transform(oof_23_plus))
        cal_dep = PlattCalibrator().fit(p_oof_raw, oof_23_plus["y_decline_yoy"].to_numpy())
        deploy_models[m_name] = (m_dep, e_dep, cal_dep)

    return {
        "comp_df": pd.DataFrame(comp_rows),
        "wf_df": pd.DataFrame(wf_rows),
        "coef_df": pd.DataFrame(coef_rows),
        "cal_df": cal_combined,
        "ctry_df": pd.DataFrame(ctry_rows),
        "sec_df": pd.DataFrame(sec_rows),
        "hist_preds_df": pd.concat(hist_preds_frames, ignore_index=True) if hist_preds_frames else pd.DataFrame(),
        "test_df": test_df,
        "probs_test_raw": probs_test_raw,
        "probs_test_cal": probs_test_cal,
        "deploy_models": deploy_models,
        "summary": {
            "horizon": horizon,
            "n_total": int(len(df)),
            "n_train": int(len(train_df)),
            "n_val": int(len(val_df)),
            "n_test": int(len(test_df)),
            "lrt_core_vs_a": lrt_core,
            "lrt_full_vs_a": lrt_full,
            "platt_params_model_b": {"a": round(calibrators["Model_B_Full"].a_, 4), "b": round(calibrators["Model_B_Full"].b_, 4)},
            "ece_test_raw_pp": ece_raw,
            "ece_test_calibrated_pp": ece_cal,
            "max_vif_model_a": max(compute_vif(train_df, MODEL_A_CLEAN).values()),
            "max_vif_model_b_full": max(compute_vif(train_df, MODEL_B_FULL_CLEAN).values()),
            "boot_test_b_vs_a": boot_te_b_vs_a,
            "boot_test_b_vs_country_bcs": boot_te_b_vs_ctry,
            "boot_test_b_vs_naive": boot_te_b_vs_naive,
            "boot_wf12_b_vs_a": boot_wf_b_vs_a,
        },
    }


# Figures (monochrome corporate white & light-gray palette)

def plot_final_evaluation(res_h0: dict, res_h1: dict, output_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(15.5, 11.2), dpi=200, facecolor="#FFFFFF")
    y0 = res_h0["test_df"]["y_decline_yoy"].to_numpy()
    y1 = res_h1["test_df"]["y_decline_yoy"].to_numpy()
    max_yr = int(res_h0["wf_df"]["year"].max())
    n_wf_yrs = int(res_h0["wf_df"]["year"].nunique())

    # Panel 1: ROC Curves h=0 & h=1
    ax = axes[0, 0]
    curves = [
        (y0, res_h0["probs_test_cal"]["Model_B_Full"], "Model B (Nowcasting h=0)", "#9E2A2B", "-"),
        (y0, res_h0["probs_test_cal"]["Model_A"], "Model A (Nowcasting h=0)", "#374151", "--"),
        (y1, res_h1["probs_test_cal"]["Model_B_Full"], "Model B (Forecasting h=1)", "#B45309", "-"),
        (y1, res_h1["probs_test_cal"]["Model_A"], "Model A (Forecasting h=1)", "#3D8B5B", "--"),
        (y0, res_h0["probs_test_cal"]["Naive_Persistence"], "Benchmark naiwny (h=0)", "#9CA3AF", ":"),
    ]
    for yt, ps, lbl, col, ls in curves:
        fpr, tpr = roc_curve_points(yt, ps)
        ax.plot(fpr, tpr, color=col, linestyle=ls, linewidth=2.1, label=f"{lbl} (AUC={roc_auc_exact(yt, ps):.3f})")
    ax.plot([0, 1], [0, 1], color="#E5E7EB", linewidth=1.0)
    ax.set_title(f"Krzywe ROC na zbiorze testowym 2025-{max_yr} (h=0 i h=1)", fontsize=11, fontweight="bold", color="#111827")
    ax.set_xlabel("False Positive Rate (1 - Specificity)", fontsize=9.2, color="#374151")
    ax.set_ylabel("True Positive Rate (Recall)", fontsize=9.2, color="#374151")
    ax.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E7EB")
    ax.grid(color="#E5E7EB", alpha=0.8)

    # Panel 2: Platt Calibration Before vs After
    ax = axes[0, 1]
    ax.plot([0, 100], [0, 100], color="#9CA3AF", linestyle="--", linewidth=1.2, label="Kalibracja idealna (y = x)")
    cal_df = res_h0["cal_df"]
    for stg, lbl, col, mk in [
        ("raw_logit", f"Model B surowy (ECE = {res_h0['summary']['ece_test_raw_pp']:.2f} pp)", "#B45309", "s"),
        ("platt_calibrated", f"Model B po kalibracji Platta (ECE = {res_h0['summary']['ece_test_calibrated_pp']:.2f} pp)", "#3D8B5B", "o"),
    ]:
        sub = cal_df[cal_df["stage"] == stg].dropna()
        ax.plot(sub["mean_pred_pct"], sub["actual_y1_pct"], marker=mk, linewidth=2.2, color=col, label=lbl)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_title(f"Kalibracja prawdopodobieństw na teście 2025-{max_yr} (przed i po)", fontsize=11, fontweight="bold", color="#111827")
    ax.set_xlabel("Przewidywane prawdopodobieństwo spadku (%)", fontsize=9.2, color="#374151")
    ax.set_ylabel("Rzeczywisty odsetek spadków (%)", fontsize=9.2, color="#374151")
    ax.legend(loc="upper left", fontsize=8.5, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E7EB")
    ax.grid(color="#E5E7EB", alpha=0.8)

    # Panel 3: Expanding-Window Walk-Forward AUC for h=0 & h=1
    ax = axes[1, 0]
    wf0 = res_h0["wf_df"]
    wf1 = res_h1["wf_df"]
    yrs = sorted(wf0["year"].unique())
    for df_w, m_key, lbl, col, mk, ls in [
        (wf0, "Model_B_Full", "Model B (Nowcasting h=0)", "#9E2A2B", "o", "-"),
        (wf0, "Model_A", "Model A (Nowcasting h=0)", "#374151", "s", "--"),
        (wf1, "Model_B_Full", "Model B (Forecasting h=1)", "#B45309", "D", "-"),
        (wf0, "Naive_Persistence", "Benchmark naiwny (h=0)", "#9CA3AF", "^", ":"),
    ]:
        s = df_w[df_w["model"] == m_key].sort_values("year")
        ax.plot(s["year"], s["roc_auc"], marker=mk, linestyle=ls, linewidth=2.0, color=col, label=lbl)
    ax.axvspan(2019.6, 2020.4, color="#FEE2E2", alpha=0.55, label="COVID-19 (2020)")
    ax.set_xticks(yrs)
    ax.set_xticklabels([str(y) for y in yrs], rotation=40, fontsize=8.5)
    ax.set_ylim(0.60, 0.96)
    ax.set_ylabel("Out-of-sample ROC-AUC", fontsize=9.2, color="#374151")
    ax.set_title(f"Stabilność w {n_wf_yrs}-letnim teście Walk-Forward (2015-{max_yr})", fontsize=11, fontweight="bold", color="#111827")
    ax.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E7EB")
    ax.grid(color="#E5E7EB", alpha=0.8)

    # Panel 4: Key Metrics Comparison Bar Chart on Test (h=0)
    ax = axes[1, 1]
    c_te = res_h0["comp_df"][(res_h0["comp_df"]["regime"] == "test_2025_plus") & ((res_h0["comp_df"]["calibrated"] == True) | (res_h0["comp_df"]["model"] == "Naive_Persistence"))]
    metrics_keys = ["accuracy_pct", "precision_pct", "recall_pct", "f1_pct", "roc_auc", "pr_auc"]
    metric_labels = ["Accuracy (%)", "Precision (%)", "Recall (%)", "F1 (%)", "ROC-AUC (x100)", "PR-AUC (x100)"]
    x = np.arange(len(metrics_keys))
    w = 0.25
    for idx_m, (m_k, lbl, col) in enumerate([
        ("Naive_Persistence", "Naiwny", "#D1D5DB"),
        ("Model_A", "Model A (IPI)", "#6B7280"),
        ("Model_B_Full", "Model B (IPI+PPI+BCS)", "#9E2A2B"),
    ]):
        row = c_te[c_te["model"] == m_k].iloc[0]
        vals = [row[k] * 100.0 if k in ("roc_auc", "pr_auc") else row[k] for k in metrics_keys]
        bars = ax.bar(x + (idx_m - 1) * w, vals, width=w, color=col, edgecolor="#374151", linewidth=0.5, label=lbl)
        for b_rect, v in zip(bars, vals):
            ax.text(b_rect.get_x() + b_rect.get_width() / 2, v + 0.8, f"{v:.1f}", ha="center", fontsize=6.8, color="#111827")
    ax.set_xticks(x)
    ax.set_xticklabels(metric_labels, fontsize=8.5)
    ax.set_ylim(0, 100)
    ax.set_ylabel("Wartość miary (skala 0-100)", fontsize=9.2, color="#374151")
    ax.set_title(f"Porównanie kluczowych miar jakości na teście 2025-{max_yr} (h=0)", fontsize=11, fontweight="bold", color="#111827")
    ax.legend(loc="lower right", fontsize=8.2, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E7EB")
    ax.grid(axis="y", color="#E5E7EB", alpha=0.8)

    fig.suptitle("Finalna ewaluacja modeli regresji logistycznej (18 państw UE x 24 działy NACE)", fontsize=13.2, fontweight="bold", y=0.99, color="#111827")
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def plot_odds_ratios(coef_df_h0: pd.DataFrame, output_path: Path) -> None:
    sub = coef_df_h0[(coef_df_h0["model"] == "Model_B_Full") & (coef_df_h0["variable"] != "intercept")].copy()
    sub = sub.sort_values("odds_ratio_1sd", ascending=True).reset_index(drop=True)

    fig, ax = plt.subplots(figsize=(11.5, 6.5), dpi=200, facecolor="#FFFFFF")
    y = np.arange(len(sub))
    ors = sub["odds_ratio_1sd"].to_numpy()
    lo = sub["or_1sd_ci95_lo"].to_numpy()
    hi = sub["or_1sd_ci95_hi"].to_numpy()

    colors = ["#9E2A2B" if v > 1.0 else "#3D8B5B" for v in ors]
    ax.axvline(1.0, color="#9CA3AF", linestyle="--", linewidth=1.2)
    for i in range(len(sub)):
        ax.errorbar(ors[i], i, xerr=[[ors[i] - lo[i]], [hi[i] - ors[i]]], fmt="o", color=colors[i], ecolor=colors[i], elinewidth=2.0, capsize=4, markersize=7)
        ax.text(hi[i] + 0.025, i, f"OR = {ors[i]:.3f} (VIF = {sub.loc[i, 'vif_train']:.2f})", va="center", fontsize=8.2, color="#111827")

    ax.set_yticks(y)
    ax.set_yticklabels(sub["label_pl"], fontsize=9.2, color="#111827")
    ax.set_xlim(0.0, max(1.65, float(hi.max()) + 0.72))
    ax.set_xlabel("Iloraz szans (Odds Ratio na +1 odch. stand. cechy, 95% CI)", fontsize=9.8, color="#374151")
    ax.set_title("Wpływ zmiennych na ryzyko spadku produkcji: Model B pełny (Nowcasting h=0, wszystkie VIF < 3)", fontsize=11.3, fontweight="bold", pad=12, color="#111827")
    ax.text(0.02, -0.14, "OR < 1 (zielony): wzrost cechy zmniejsza ryzyko spadku | OR > 1 (czerwony): wzrost cechy zwiększa ryzyko spadku", transform=ax.transAxes, fontsize=8.3, color="#4B5563")
    ax.grid(axis="x", color="#E5E7EB", alpha=0.8)

    plt.tight_layout()
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def plot_confusion_matrices(res_h0: dict, output_path: Path) -> None:
    c_te = res_h0["comp_df"][(res_h0["comp_df"]["regime"] == "test_2025_plus") & ((res_h0["comp_df"]["calibrated"] == True) | (res_h0["comp_df"]["model"] == "Naive_Persistence"))]
    max_yr = int(res_h0["wf_df"]["year"].max())
    n_test = int(len(res_h0["test_df"]))
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), dpi=200, facecolor="#FFFFFF")
    for ax, (m_k, title) in zip(axes, [
        ("Naive_Persistence", "Benchmark naiwny"),
        ("Model_A", "Model A (tylko IPI, skalibrowany)"),
        ("Model_B_Full", "Model B pełny (IPI+PPI+BCS, skalibrowany)"),
    ]):
        r = c_te[c_te["model"] == m_k].iloc[0]
        cm = np.array([[r["tn"], r["fp"]], [r["fn"], r["tp"]]], dtype=int)
        cm_pct = 100.0 * cm / cm.sum()
        ax.imshow(cm_pct, cmap="Greys", vmin=0, vmax=55)
        ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
        ax.set_xticklabels(["Prognoza: Wzrost (0)", "Prognoza: Spadek (1)"], fontsize=8.5, color="#111827")
        ax.set_yticklabels(["Fakt: Wzrost (0)", "Fakt: Spadek (1)"], fontsize=8.5, color="#111827")
        for i in range(2):
            for j in range(2):
                col = "#FFFFFF" if cm_pct[i, j] > 30 else "#111827"
                ax.text(j, i, f"{cm[i, j]:,}\n({cm_pct[i, j]:.1f}%)", ha="center", va="center", fontsize=10, fontweight="bold", color=col)
        ax.set_title(f"{title}\nAcc={r['accuracy_pct']:.1f}% | Rec={r['recall_pct']:.1f}% | Prec={r['precision_pct']:.1f}%", fontsize=9.8, fontweight="bold", color="#111827")
    fig.suptitle(f"Macierze pomyłek na zbiorze testowym 2025-{max_yr} (n = {n_test:,}, próg = 50%)", fontsize=12.5, fontweight="bold", y=0.99, color="#111827")
    plt.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def plot_live_alerts_heatmap(live_df: pd.DataFrame, target_ym: str, generated_str: str, output_path: Path) -> None:
    mat = pd.DataFrame(np.nan, index=APPROVED_COUNTRIES, columns=NACE24)
    for _, r in live_df.iterrows():
        mat.loc[r["country"], r["sector"]] = r["prob_model_b_pct"]

    fig, ax = plt.subplots(figsize=(16.5, 8.8), dpi=200, facecolor="#FFFFFF")
    data = mat.values
    # 6-tier green-yellow-red corporate risk palette matching the HTML dashboard legend
    bounds = [0, 20, 35, 50, 65, 80, 100.01]
    tier_colors = ["#3D8B5B", "#B7DFC5", "#FBF3C4", "#F4D078", "#D96B6B", "#9E2A2B"]
    cmap = mcolors.ListedColormap(tier_colors)
    cmap.set_bad("#F3F4F6")
    norm = mcolors.BoundaryNorm(bounds, cmap.N)
    im = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, norm=norm, aspect="auto")

    ax.set_xticks(np.arange(len(NACE24)))
    ax.set_yticks(np.arange(len(APPROVED_COUNTRIES)))
    ax.set_xticklabels(NACE24, fontsize=9, fontweight="bold", color="#111827")
    ax.set_yticklabels([f"{c} ({COUNTRY_PL[c]})" for c in APPROVED_COUNTRIES], fontsize=9, color="#111827")
    ax.set_xticks(np.arange(-0.5, len(NACE24), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(APPROVED_COUNTRIES), 1), minor=True)
    ax.grid(which="minor", color="#FFFFFF", linestyle="-", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)

    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if np.isnan(v):
                ax.text(j, i, "-", ha="center", va="center", fontsize=7.5, color="#9CA3AF")
            else:
                col = "#FFFFFF" if (v < 20 or v >= 65) else "#111827"
                ax.text(j, i, f"{v:.0f}%", ha="center", va="center", fontsize=7.2, color=col, fontweight="bold" if (v >= 65 or v < 20) else "normal")

    cbar = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02, ticks=[0, 20, 35, 50, 65, 80, 100])
    cbar.ax.set_yticklabels(["0%", "20%", "35%", "50%", "65%", "80%", "100%"], fontsize=8.5, color="#374151")
    cbar.set_label("Prawdopodobieństwo spadku produkcji r/r (%)", fontsize=9.5, color="#111827")

    n_hi = int((live_df["prob_model_b_pct"] >= 65.0).sum())
    n_lo = int((live_df["prob_model_b_pct"] < 35.0).sum())
    fig.suptitle(f"European Industrial Early Warning System: aktualne prognozy na {target_ym} (Model B)", fontsize=13.2, fontweight="bold", y=0.975, color="#111827")
    ax.set_title(
        f"Data wygenerowania: {generated_str} | Oceniono {len(live_df)} par | "
        f"Wysokie ryzyko (>=65%): {n_hi} | Niskie (<35%): {n_lo} | Puste: brak/poufne w Eurostacie",
        fontsize=9.2, color="#4B5563", pad=10,
    )
    ax.set_xlabel("Dział NACE Rev. 2 (C10-C33)", fontsize=10, color="#111827")
    ax.set_ylabel("Państwo UE-18", fontsize=10, color="#111827")
    plt.tight_layout(rect=[0, 0.01, 1, 0.945])
    fig.savefig(output_path, dpi=200, facecolor="#FFFFFF")
    plt.close(fig)


def main() -> None:
    print("Trening i ewaluacja finalnych modeli regresji logistycznej (h=0 i h=1)...")
    res_h0 = evaluate_horizon("nowcast_h0", PROCESSED_DIR / "panel_nowcast_h0.csv")
    res_h1 = evaluate_horizon("forecast_h1", PROCESSED_DIR / "panel_forecast_h1.csv")

    comp_all = pd.concat([res_h0["comp_df"], res_h1["comp_df"]], ignore_index=True)
    wf_all = pd.concat([res_h0["wf_df"], res_h1["wf_df"]], ignore_index=True)
    coef_all = pd.concat([res_h0["coef_df"], res_h1["coef_df"]], ignore_index=True)
    cal_all = pd.concat([res_h0["cal_df"], res_h1["cal_df"]], ignore_index=True)
    ctry_all = pd.concat([res_h0["ctry_df"], res_h1["ctry_df"]], ignore_index=True)
    sec_all = pd.concat([res_h0["sec_df"], res_h1["sec_df"]], ignore_index=True)

    comp_all.to_csv(REPORTS_DIR / "final_model_comparison.csv", index=False, encoding="utf-8-sig")
    wf_all.to_csv(REPORTS_DIR / "final_walk_forward_by_year.csv", index=False, encoding="utf-8-sig")
    coef_all.to_csv(REPORTS_DIR / "final_coefficients_and_odds_ratios.csv", index=False, encoding="utf-8-sig")
    cal_all.to_csv(REPORTS_DIR / "final_calibration_table.csv", index=False, encoding="utf-8-sig")
    ctry_all.to_csv(REPORTS_DIR / "final_country_metrics.csv", index=False, encoding="utf-8-sig")
    sec_all.to_csv(REPORTS_DIR / "final_sector_metrics.csv", index=False, encoding="utf-8-sig")
    res_h0["hist_preds_df"].to_csv(REPORTS_DIR / "historical_predictions_recent.csv", index=False, encoding="utf-8-sig")

    # Score latest target month
    live_in = pd.read_csv(PROCESSED_DIR / "live_inputs_latest.csv")
    target_ym = str(live_in["date"].iloc[0])
    generated_str = date.today().isoformat()

    scored_parts = []
    for h_key, res_obj in [("nowcast_h0", res_h0), ("forecast_h1", res_h1)]:
        sub = live_in[live_in["horizon_used"] == h_key].copy()
        if sub.empty:
            continue
        m_a, e_a, c_a = res_obj["deploy_models"]["Model_A"]
        m_b, e_b, c_b = res_obj["deploy_models"]["Model_B_Full"]
        p_a = c_a.transform(m_a.predict_proba(e_a.transform(sub)))
        p_b = c_b.transform(m_b.predict_proba(e_b.transform(sub)))
        sub["prob_model_a_pct"] = np.round(100.0 * p_a, 2)
        sub["prob_model_b_pct"] = np.round(100.0 * p_b, 2)
        sub["prob_diff_b_minus_a_pp"] = np.round(sub["prob_model_b_pct"] - sub["prob_model_a_pct"], 2)
        sub["risk_tier"] = [risk_tier(v) for v in sub["prob_model_b_pct"]]
        sub["country_name_pl"] = sub["country"].map(COUNTRY_PL)
        sub["sector_name_pl"] = sub["sector"].map(NACE_PL)
        scored_parts.append(sub)

    live_out = pd.concat(scored_parts, ignore_index=True).sort_values("prob_model_b_pct", ascending=False).reset_index(drop=True)
    live_cols = [
        "country", "country_name_pl", "sector", "sector_name_pl", "date", "horizon_used",
        "prob_model_a_pct", "prob_model_b_pct", "prob_diff_b_minus_a_pp", "risk_tier",
        "ipi_carryover_pct", "ipi_yoy", "ipi_trend_3m_6m_pct", "ppi_yoy",
        "industry_confidence", "production_expectations", "order_books",
    ]
    live_out[live_cols].to_csv(REPORTS_DIR / "live_forecasts_latest.csv", index=False, encoding="utf-8-sig")

    wf_h0_b = comp_all[(comp_all["horizon"] == "nowcast_h0") & (comp_all["regime"] == "walk_forward_2015_plus") & (comp_all["model"] == "Model_B_Full")].iloc[0]
    wf_h1_b = comp_all[(comp_all["horizon"] == "forecast_h1") & (comp_all["regime"] == "walk_forward_2015_plus") & (comp_all["model"] == "Model_B_Full")].iloc[0]

    eval_summary = {
        "generated_date": generated_str,
        "nowcast_h0": {**res_h0["summary"], "ece_wf12_calibrated_pp": float(wf_h0_b["ece_pp"])},
        "forecast_h1": {**res_h1["summary"], "ece_wf12_calibrated_pp": float(wf_h1_b["ece_pp"])},
        "live_latest": {
            "target_month": target_ym,
            "generated_date": generated_str,
            "total_scored_pairs": int(len(live_out)),
            "mean_risk_model_b_pct": round(float(live_out["prob_model_b_pct"].mean()), 2),
            "high_risk_ge65_count": int((live_out["prob_model_b_pct"] >= 65.0).sum()),
            "moderate_risk_35_65_count": int(((live_out["prob_model_b_pct"] >= 35.0) & (live_out["prob_model_b_pct"] < 65.0)).sum()),
            "low_risk_lt35_count": int((live_out["prob_model_b_pct"] < 35.0).sum()),
            "top_5_highest_risk": live_out[live_cols].head(5).to_dict(orient="records"),
            "top_5_lowest_risk": live_out[live_cols].tail(5).to_dict(orient="records"),
            "country_mean_risk_pct": live_out.groupby("country")["prob_model_b_pct"].mean().round(2).sort_values(ascending=False).to_dict(),
        },
    }
    (REPORTS_DIR / "final_evaluation_summary.json").write_text(
        json.dumps(eval_summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )

    plot_final_evaluation(res_h0, res_h1, FIGURES_DIR / "final_model_evaluation.png")
    plot_odds_ratios(res_h0["coef_df"], FIGURES_DIR / "final_odds_ratios.png")
    plot_confusion_matrices(res_h0, FIGURES_DIR / "final_confusion_matrices.png")
    plot_live_alerts_heatmap(live_out, target_ym, generated_str, FIGURES_DIR / "live_alerts_latest_heatmap.png")

    show = ["horizon", "model", "calibrated", "accuracy_pct", "precision_pct", "recall_pct", "specificity_pct", "f1_pct", "roc_auc", "pr_auc", "log_loss", "brier_score", "ece_pp"]
    print("\nWyniki na zbiorze testowym (2025+, skalibrowane):")
    print(comp_all[(comp_all["regime"] == "test_2025_plus") & ((comp_all["calibrated"] == True) | (comp_all["model"] == "Naive_Persistence"))][show].to_string(index=False))
    print(f"\nPrognozy bieżące ({target_ym}) zapisane w reports/live_forecasts_latest.csv ({len(live_out)} par).")


if __name__ == "__main__":
    main()
