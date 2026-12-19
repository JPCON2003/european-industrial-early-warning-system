#!/usr/bin/env python3
"""
Moduł estymacji regresji logistycznej (MLE / Newton-Raphson), metryk klasyfikacji,
kalibracji, VIF oraz kroczącego backtestingu historycznego (od 2015 r.).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

APPROVED_COUNTRIES = [
    "AT", "BE", "BG", "CZ", "DK", "FI", "FR", "EL", "ES",
    "NL", "LT", "DE", "PL", "PT", "RO", "SE", "HU", "IT",
]
NACE24 = [f"C{i}" for i in range(10, 34)]
MONTHS_12 = list(range(1, 13))

MODEL_A_NUM = [
    "ipi_lag_1",
    "ipi_lag_3",
    "ipi_lag_12",
    "ipi_mom",
    "ipi_yoy",
    "ipi_avg_3m",
    "ipi_avg_6m",
    "ipi_volatility_6m",
]
MODEL_B_CORE_NUM = MODEL_A_NUM + [
    "ppi_yoy",
    "industry_confidence",
]
MODEL_B_FULL_NUM = MODEL_A_NUM + [
    "ppi_yoy",
    "ppi_mom",
    "industry_confidence",
    "industry_confidence_change",
    "production_expectations",
    "order_books",
]
MODEL_B_COUNTRY_BCS_NUM = MODEL_A_NUM + [
    "ppi_yoy",
    "ppi_mom",
    "country_industry_confidence",
    "country_industry_confidence_change",
    "country_production_expectations",
    "country_order_books",
]
MODEL_B_LOW_VIF_NUM = [
    "ipi_lag_1",
    "ipi_mom",
    "ipi_yoy",
    "ipi_volatility_6m",
    "ppi_yoy",
    "ppi_mom",
    "industry_confidence_change",
    "production_expectations",
    "order_books",
]


# Design Matrix Builder (fit on training split only)

class FeatureEncoder:
    """Standardizes numeric features using training statistics and builds fixed FE dummies."""

    def __init__(self, num_cols: list[str], clip_z: float | None = None) -> None:
        self.num_cols = list(num_cols)
        self.clip_z = clip_z
        self.means_: np.ndarray | None = None
        self.stds_: np.ndarray | None = None
        self.col_names_: list[str] = []

    def fit(self, df: pd.DataFrame) -> "FeatureEncoder":
        X_num = df[self.num_cols].to_numpy(dtype=np.float64)
        self.means_ = np.mean(X_num, axis=0)
        self.stds_ = np.std(X_num, axis=0, ddof=0)
        self.stds_[self.stds_ < 1e-12] = 1.0
        self.col_names_ = (
            ["intercept"]
            + self.num_cols
            + [f"country_{c}" for c in APPROVED_COUNTRIES[1:]]
            + [f"sector_{s}" for s in NACE24[1:]]
            + [f"month_{m}" for m in MONTHS_12[1:]]
        )
        return self

    def transform(self, df: pd.DataFrame) -> np.ndarray:
        assert self.means_ is not None and self.stds_ is not None
        n = len(df)
        X_num = (df[self.num_cols].to_numpy(dtype=np.float64) - self.means_) / self.stds_
        if self.clip_z is not None:
            X_num = np.clip(X_num, -self.clip_z, self.clip_z)

        c_arr = df["country"].to_numpy()
        s_arr = df["sector"].to_numpy()
        m_arr = df["month"].to_numpy()

        X_c = np.column_stack([(c_arr == c).astype(np.float64) for c in APPROVED_COUNTRIES[1:]])
        X_s = np.column_stack([(s_arr == s).astype(np.float64) for s in NACE24[1:]])
        X_m = np.column_stack([(m_arr == m).astype(np.float64) for m in MONTHS_12[1:]])

        return np.column_stack([np.ones(n, dtype=np.float64), X_num, X_c, X_s, X_m])


# Exact Newton-Raphson (IRLS) Logistic Regression

def sigmoid(z: np.ndarray) -> np.ndarray:
    z_clip = np.clip(z, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-z_clip))


class ExactLogisticRegression:
    """MLE Logistic Regression solved via damped Newton-Raphson / IRLS."""

    def __init__(self, l2_penalty: float = 1e-6, max_iter: int = 40, tol: float = 1e-8) -> None:
        self.l2_penalty = l2_penalty
        self.max_iter = max_iter
        self.tol = tol
        self.beta_: np.ndarray | None = None
        self.cov_: np.ndarray | None = None
        self.loglik_: float = float("nan")
        self.converged_: bool = False

    def fit(self, X: np.ndarray, y: np.ndarray) -> "ExactLogisticRegression":
        _, p = X.shape
        beta = np.zeros(p, dtype=np.float64)
        p0 = np.clip(np.mean(y), 1e-6, 1.0 - 1e-6)
        beta[0] = math.log(p0 / (1.0 - p0))

        reg = np.eye(p, dtype=np.float64) * self.l2_penalty
        reg[0, 0] = 0.0  # never penalize intercept

        for _ in range(self.max_iter):
            eta = X @ beta
            mu = sigmoid(eta)
            w = np.clip(mu * (1.0 - mu), 1e-9, None)
            grad = X.T @ (y - mu) - (reg @ beta)
            H = (X.T * w) @ X + reg
            try:
                step = np.linalg.solve(H, grad)
            except np.linalg.LinAlgError:
                step = np.linalg.lstsq(H, grad, rcond=None)[0]

            # Backtracking line search for guaranteed ascent
            cur_obj = self._penalized_ll(X, y, beta, reg)
            alpha = 1.0
            while alpha > 1e-4:
                cand = beta + alpha * step
                if self._penalized_ll(X, y, cand, reg) >= cur_obj - 1e-10:
                    beta = cand
                    break
                alpha *= 0.5
            else:
                beta = beta + alpha * step

            if float(np.max(np.abs(alpha * step))) < self.tol:
                self.converged_ = True
                break

        self.beta_ = beta
        mu = sigmoid(X @ beta)
        w = np.clip(mu * (1.0 - mu), 1e-9, None)
        H = (X.T * w) @ X + reg
        try:
            self.cov_ = np.linalg.inv(H)
        except np.linalg.LinAlgError:
            self.cov_ = np.linalg.pinv(H)
        eps = 1e-15
        mu_c = np.clip(mu, eps, 1.0 - eps)
        self.loglik_ = float(np.sum(y * np.log(mu_c) + (1.0 - y) * np.log(1.0 - mu_c)))
        return self

    @staticmethod
    def _penalized_ll(X: np.ndarray, y: np.ndarray, beta: np.ndarray, reg: np.ndarray) -> float:
        mu = np.clip(sigmoid(X @ beta), 1e-15, 1.0 - 1e-15)
        return float(np.sum(y * np.log(mu) + (1.0 - y) * np.log(1.0 - mu)) - 0.5 * (beta @ reg @ beta))

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        assert self.beta_ is not None
        return sigmoid(X @ self.beta_)


# VIF & Exact Classification / Calibration Metrics

def compute_vif(df: pd.DataFrame, cols: list[str]) -> dict[str, float]:
    """Compute Variance Inflation Factors for continuous features on training data."""
    X = df[cols].to_numpy(dtype=np.float64)
    X = (X - X.mean(axis=0)) / np.where(X.std(axis=0) > 1e-12, X.std(axis=0), 1.0)
    corr = np.corrcoef(X, rowvar=False)
    try:
        inv_corr = np.linalg.inv(corr)
        vifs = np.diag(inv_corr)
    except np.linalg.LinAlgError:
        vifs = np.diag(np.linalg.pinv(corr))
    return {c: round(float(v), 2) for c, v in zip(cols, vifs)}


def roc_auc_exact(y_true: np.ndarray, y_score: np.ndarray) -> float:
    """Tie-aware ROC-AUC using average ranks (Mann-Whitney U)."""
    y_true = np.asarray(y_true, dtype=np.int64)
    y_score = np.asarray(y_score, dtype=np.float64)
    n_pos = int(np.sum(y_true == 1))
    n_neg = int(np.sum(y_true == 0))
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    order = np.argsort(y_score, kind="mergesort")
    sorted_scores = y_score[order]
    sorted_y = y_true[order]
    n = len(y_score)
    ranks = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        ranks[i : j + 1] = avg_rank
        i = j + 1
    sum_pos_ranks = float(np.sum(ranks[sorted_y == 1]))
    return (sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def pr_auc_exact(y_true: np.ndarray, y_score: np.ndarray) -> float:
    """Average Precision (PR-AUC)."""
    y_true = np.asarray(y_true, dtype=np.int64)
    y_score = np.asarray(y_score, dtype=np.float64)
    n_pos = int(np.sum(y_true == 1))
    if n_pos == 0:
        return float("nan")
    order = np.argsort(-y_score, kind="mergesort")
    y_sorted = y_true[order]
    s_sorted = y_score[order]
    # Group ties
    distinct_idx = np.where(np.diff(s_sorted) != 0)[0]
    thr_idx = np.r_[distinct_idx, len(s_sorted) - 1]
    tps = np.cumsum(y_sorted)[thr_idx]
    fps = (thr_idx + 1) - tps
    prec = tps / (tps + fps)
    rec = tps / n_pos
    rec_prev = np.r_[0.0, rec[:-1]]
    return float(np.sum((rec - rec_prev) * prec))


def calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> tuple[pd.DataFrame, float]:
    """Compute equal-width calibration curve bins and Expected Calibration Error (ECE)."""
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    rows = []
    ece = 0.0
    n = len(y_true)
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if b == n_bins - 1 else y_prob < hi)
        cnt = int(np.sum(mask))
        if cnt > 0:
            mp = float(np.mean(y_prob[mask]))
            ao = float(np.mean(y_true[mask]))
            ece += (cnt / n) * abs(mp - ao)
            rows.append({"bin": f"{int(lo*100)}–{int(hi*100)}%", "count": cnt, "mean_pred_pct": round(100 * mp, 2), "actual_y1_pct": round(100 * ao, 2), "abs_error_pp": round(100 * abs(mp - ao), 2)})
        else:
            rows.append({"bin": f"{int(lo*100)}–{int(hi*100)}%", "count": 0, "mean_pred_pct": np.nan, "actual_y1_pct": np.nan, "abs_error_pp": np.nan})
    return pd.DataFrame(rows), round(100.0 * ece, 2)


def compute_all_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.50) -> dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    y_prob = np.clip(np.asarray(y_prob, dtype=np.float64), 1e-15, 1.0 - 1e-15)
    y_pred = (y_prob >= threshold).astype(np.int64)

    tp = int(np.sum((y_pred == 1) & (y_true == 1)))
    tn = int(np.sum((y_pred == 0) & (y_true == 0)))
    fp = int(np.sum((y_pred == 1) & (y_true == 0)))
    fn = int(np.sum((y_pred == 0) & (y_true == 1)))
    n = len(y_true)

    acc = (tp + tn) / n if n else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    spec = tn / (tn + fp) if (tn + fp) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0

    auc = roc_auc_exact(y_true, y_prob)
    prauc = pr_auc_exact(y_true, y_prob)
    logloss = float(-np.mean(y_true * np.log(y_prob) + (1.0 - y_true) * np.log(1.0 - y_prob)))
    brier = float(np.mean((y_prob - y_true) ** 2))
    prior = float(np.mean(y_true))
    brier_clim = prior * (1.0 - prior)
    bss = 1.0 - (brier / brier_clim) if brier_clim > 1e-12 else 0.0
    _, ece_pp = calibration_bins(y_true, y_prob, n_bins=10)

    return {
        "n_obs": n,
        "y1_rate_pct": round(100.0 * prior, 2),
        "threshold": threshold,
        "accuracy_pct": round(100.0 * acc, 2),
        "precision_pct": round(100.0 * prec, 2),
        "recall_pct": round(100.0 * rec, 2),
        "specificity_pct": round(100.0 * spec, 2),
        "f1_pct": round(100.0 * f1, 2),
        "roc_auc": round(auc, 4),
        "pr_auc": round(prauc, 4),
        "log_loss": round(logloss, 4),
        "brier_score": round(brier, 4),
        "brier_skill_score": round(bss, 4),
        "ece_pp": ece_pp,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def month_cluster_bootstrap_diff(
    dates: np.ndarray,
    y_true: np.ndarray,
    prob_a: np.ndarray,
    prob_b: np.ndarray,
    n_boot: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Month-clustered paired bootstrap for delta ROC-AUC and delta Brier Score (B minus A)."""
    rng = np.random.default_rng(seed)
    uniq_dates = np.unique(dates)
    idx_by_date = [np.where(dates == d)[0] for d in uniq_dates]
    m = len(uniq_dates)

    d_auc = np.empty(n_boot, dtype=np.float64)
    d_brier = np.empty(n_boot, dtype=np.float64)
    d_ll = np.empty(n_boot, dtype=np.float64)

    pa_c = np.clip(prob_a, 1e-15, 1.0 - 1e-15)
    pb_c = np.clip(prob_b, 1e-15, 1.0 - 1e-15)

    for b in range(n_boot):
        drawn = rng.integers(0, m, size=m)
        idx = np.concatenate([idx_by_date[k] for k in drawn])
        yt = y_true[idx]
        pa = pa_c[idx]
        pb = pb_c[idx]
        d_auc[b] = roc_auc_exact(yt, pb) - roc_auc_exact(yt, pa)
        d_brier[b] = float(np.mean((pb - yt) ** 2) - np.mean((pa - yt) ** 2))
        ll_a = -np.mean(yt * np.log(pa) + (1 - yt) * np.log(1 - pa))
        ll_b = -np.mean(yt * np.log(pb) + (1 - yt) * np.log(1 - pb))
        d_ll[b] = float(ll_b - ll_a)

    return {
        "n_months_clustered": int(m),
        "delta_auc_mean": round(float(np.mean(d_auc)), 4),
        "delta_auc_ci95_lo": round(float(np.percentile(d_auc, 2.5)), 4),
        "delta_auc_ci95_hi": round(float(np.percentile(d_auc, 97.5)), 4),
        "prob_b_beats_a_auc_pct": round(float(100.0 * np.mean(d_auc > 0)), 1),
        "delta_brier_mean": round(float(np.mean(d_brier)), 4),
        "delta_brier_ci95_lo": round(float(np.percentile(d_brier, 2.5)), 4),
        "delta_brier_ci95_hi": round(float(np.percentile(d_brier, 97.5)), 4),
        "delta_logloss_mean": round(float(np.mean(d_ll)), 4),
        "delta_logloss_ci95_lo": round(float(np.percentile(d_ll, 2.5)), 4),
        "delta_logloss_ci95_hi": round(float(np.percentile(d_ll, 97.5)), 4),
    }


def fit_and_predict_naive(train_df: pd.DataFrame, eval_df: pd.DataFrame) -> np.ndarray:
    """Calibrated naive persistence: P(Y_t = 1 | Y_{t-lag}) estimated on train."""
    p_given_1 = float(train_df.loc[train_df["naive_y_prev"] == 1, "y_decline_yoy"].mean())
    p_given_0 = float(train_df.loc[train_df["naive_y_prev"] == 0, "y_decline_yoy"].mean())
    return np.where(eval_df["naive_y_prev"].to_numpy() == 1, p_given_1, p_given_0)


def fit_and_predict_logit(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    num_cols: list[str],
) -> tuple[np.ndarray, ExactLogisticRegression, FeatureEncoder]:
    enc = FeatureEncoder(num_cols).fit(train_df)
    X_tr = enc.transform(train_df)
    y_tr = train_df["y_decline_yoy"].to_numpy(dtype=np.float64)
    model = ExactLogisticRegression(l2_penalty=1e-6).fit(X_tr, y_tr)
    X_ev = enc.transform(eval_df)
    probs = model.predict_proba(X_ev)
    return probs, model, enc


def roc_curve_points(y_true: np.ndarray, y_score: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    order = np.argsort(-y_score, kind="mergesort")
    y_s = y_true[order]
    n_pos = np.sum(y_s == 1)
    n_neg = np.sum(y_s == 0)
    tps = np.cumsum(y_s == 1)
    fps = np.cumsum(y_s == 0)
    idx = np.linspace(0, len(y_s) - 1, 250, dtype=int)
    return np.r_[0.0, fps[idx] / n_neg, 1.0], np.r_[0.0, tps[idx] / n_pos, 1.0]


# Plotting Backtest Diagnostics

def plot_backtest_overview(
    test_df_h0: pd.DataFrame,
    probs_test_h0: dict[str, np.ndarray],
    wf_yearly_h0: pd.DataFrame,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(17.5, 5.6), dpi=200)
    y_te = test_df_h0["y_decline_yoy"].to_numpy()

    # Panel 1: ROC curve on test split (2025+)
    ax = axes[0]
    styles = [
        ("Naive_Persistence", "Benchmark naiwny (utrzymanie kierunku)", "#78909C", "--"),
        ("Model_A", "Model A (tylko IPI)", "#1565C0", "-."),
        ("Model_B_CountryBCS", "Model B (PPI + BCS krajowy)", "#00897B", ":"),
        ("Model_B_Full", "Model B pełny (PPI + BCS podsektorowy)", "#C62828", "-"),
    ]
    for key, lbl, col, ls in styles:
        fpr, tpr = roc_curve_points(y_te, probs_test_h0[key])
        auc_val = roc_auc_exact(y_te, probs_test_h0[key])
        ax.plot(fpr, tpr, label=f"{lbl} (AUC={auc_val:.3f})", color=col, linestyle=ls, linewidth=2.2)
    ax.plot([0, 1], [0, 1], color="#CFD8DC", linestyle="-", linewidth=1.0)
    ax.set_xlabel("False Positive Rate (1 - Specificity)", fontsize=9.5)
    ax.set_ylabel("True Positive Rate (Recall / Czułość)", fontsize=9.5)
    ax.set_title("Krzywa ROC: Zbiór testowy 2025+ (h=0)", fontsize=11, fontweight="bold")
    ax.legend(loc="lower right", fontsize=7.8)
    ax.grid(alpha=0.3)

    # Panel 2: Calibration curve on test split (2025+)
    ax = axes[1]
    ax.plot([0, 100], [0, 100], color="#455A64", linestyle="--", linewidth=1.2, label="Kalibracja idealna (y = x)")
    for key, lbl, col, mk in [
        ("Model_A", "Model A (tylko IPI)", "#1565C0", "s"),
        ("Model_B_Full", "Model B pełny (PPI + BCS podsekt.)", "#C62828", "o"),
    ]:
        cal_df, ece = calibration_bins(y_te, probs_test_h0[key], n_bins=10)
        cal_v = cal_df.dropna()
        ax.plot(cal_v["mean_pred_pct"], cal_v["actual_y1_pct"], marker=mk, linewidth=2.2, color=col, label=f"{lbl} (ECE={ece:.2f} pp)")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Przewidywane prawdopodobieństwo spadku (%)", fontsize=9.5)
    ax.set_ylabel("Rzeczywisty odsetek spadków od 2025 r. (%)", fontsize=9.5)
    ax.set_title("Wiarygodność prawdopodobieństw (kalibracja)", fontsize=11, fontweight="bold")
    ax.legend(loc="upper left", fontsize=8.0)
    ax.grid(alpha=0.3)

    # Panel 3: Expanding-Window Walk-Forward ROC-AUC (from 2015)
    ax = axes[2]
    yrs = sorted(wf_yearly_h0["year"].unique())
    for key, lbl, col, mk, ls in [
        ("Naive_Persistence", "Naiwny", "#78909C", "^", "--"),
        ("Model_A", "Model A", "#1565C0", "s", "-."),
        ("Model_B_Full", "Model B (podsekt.)", "#C62828", "o", "-"),
    ]:
        sub = wf_yearly_h0[wf_yearly_h0["model"] == key].sort_values("year")
        ax.plot(sub["year"], sub["roc_auc"], marker=mk, linestyle=ls, linewidth=2.0, color=col, label=lbl)
    ax.axvspan(2019.6, 2020.4, color="#FFCDD2", alpha=0.35, label="Szok COVID-19 (2020)")
    ax.set_xticks(yrs)
    ax.set_xticklabels([str(y) for y in yrs], rotation=45, fontsize=8.2)
    ax.set_ylim(0.55, 0.95)
    ax.set_ylabel("Out-of-sample ROC-AUC", fontsize=9.5)
    ax.set_title("Walk-Forward Backtest rok po roku (od 2015 r.)", fontsize=11, fontweight="bold")
    ax.legend(loc="lower right", fontsize=8.0)
    ax.grid(alpha=0.3)

    fig.suptitle("Backtesting European Industrial Early Warning System (18 państw UE × 24 działy NACE, Nowcasting h=0)", fontsize=13, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_country_sector_backtest(
    ctry_df: pd.DataFrame,
    sec_df: pd.DataFrame,
    output_path: Path,
) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7.5), dpi=200)

    c_s = ctry_df.sort_values("model_b_roc_auc", ascending=True).reset_index(drop=True)
    y1 = np.arange(len(c_s))
    ax1.barh(y1 - 0.18, c_s["model_a_roc_auc"], height=0.34, color="#1565C0", alpha=0.85, label="Model A (IPI)")
    ax1.barh(y1 + 0.18, c_s["model_b_roc_auc"], height=0.34, color="#C62828", alpha=0.88, label="Model B (IPI + PPI + BCS)")
    ax1.axvline(0.75, color="#455A64", linestyle="--", linewidth=0.9)
    ax1.axvline(0.80, color="#2E7D32", linestyle=":", linewidth=0.9)
    ax1.set_yticks(y1)
    ax1.set_yticklabels(c_s["country"], fontsize=9)
    ax1.set_xlim(0.50, 0.98)
    ax1.set_xlabel("Out-of-sample ROC-AUC (Test 2025+)", fontsize=9.5)
    ax1.set_title("Skuteczność prognoz według 18 państw UE", fontsize=11.5, fontweight="bold")
    ax1.legend(loc="lower right", fontsize=8.5)
    ax1.grid(axis="x", alpha=0.3)
    for i, r in c_s.iterrows():
        ax1.text(max(r["model_a_roc_auc"], r["model_b_roc_auc"]) + 0.005, i, f"{r['model_b_roc_auc']:.3f}", va="center", fontsize=7.5)

    s_s = sec_df.sort_values("model_b_roc_auc", ascending=True).reset_index(drop=True)
    y2 = np.arange(len(s_s))
    ax2.barh(y2 - 0.18, s_s["model_a_roc_auc"], height=0.34, color="#1565C0", alpha=0.85, label="Model A (IPI)")
    ax2.barh(y2 + 0.18, s_s["model_b_roc_auc"], height=0.34, color="#C62828", alpha=0.88, label="Model B (IPI + PPI + BCS)")
    ax2.axvline(0.75, color="#455A64", linestyle="--", linewidth=0.9)
    ax2.axvline(0.80, color="#2E7D32", linestyle=":", linewidth=0.9)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(s_s["sector"], fontsize=8.5)
    ax2.set_xlim(0.50, 0.98)
    ax2.set_xlabel("Out-of-sample ROC-AUC (Test 2025+)", fontsize=9.5)
    ax2.set_title("Skuteczność prognoz według 24 działów NACE", fontsize=11.5, fontweight="bold")
    ax2.legend(loc="lower right", fontsize=8.5)
    ax2.grid(axis="x", alpha=0.3)
    for i, r in s_s.iterrows():
        ax2.text(max(r["model_a_roc_auc"], r["model_b_roc_auc"]) + 0.005, i, f"{r['model_b_roc_auc']:.3f}", va="center", fontsize=7.2)

    fig.suptitle("Backtesting out-of-sample (2025+, h=0): Model A vs Model B według państw i branż", fontsize=13, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


# Main Backtest Runner

def run_horizon_backtest(horizon_label: str, csv_path: Path) -> dict[str, Any]:
    df = pd.read_csv(csv_path)
    train_2005 = df[df["split"] == "train"].copy()
    train_2010 = df[(df["split"] == "train") & (df["year"] >= 2010)].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    # Also evaluate Train+Val (2005-2024) -> Test (2025+) as deployment check
    trainval_df = df[df["year"] <= 2024].copy()

    model_specs = {
        "Model_A": MODEL_A_NUM,
        "Model_B_Core": MODEL_B_CORE_NUM,
        "Model_B_Full": MODEL_B_FULL_NUM,
        "Model_B_CountryBCS": MODEL_B_COUNTRY_BCS_NUM,
        "Model_B_LowVIF": MODEL_B_LOW_VIF_NUM,
    }

    summary_rows = []
    probs_test_2005: dict[str, np.ndarray] = {}
    fitted_models: dict[str, tuple[ExactLogisticRegression, FeatureEncoder]] = {}

    # 1. Fixed Hold-out: Train 2005-2022 -> Val 2023-2024 & Test 2025+
    for eval_name, tr_set, ev_set in [
        ("val_2023_2024_tr2005", train_2005, val_df),
        ("test_2025_plus_tr2005", train_2005, test_df),
        ("test_2025_plus_tr2010", train_2010, test_df),
        ("test_2025_plus_tr2005_2024", trainval_df, test_df),
    ]:
        y_ev = ev_set["y_decline_yoy"].to_numpy()
        p_naive = fit_and_predict_naive(tr_set, ev_set)
        m_naive = compute_all_metrics(y_ev, p_naive)
        summary_rows.append({"horizon": horizon_label, "regime": eval_name, "model": "Naive_Persistence", **m_naive})
        if eval_name == "test_2025_plus_tr2005":
            probs_test_2005["Naive_Persistence"] = p_naive

        for m_name, cols in model_specs.items():
            p_ev, mod, enc = fit_and_predict_logit(tr_set, ev_set, cols)
            met = compute_all_metrics(y_ev, p_ev)
            summary_rows.append({"horizon": horizon_label, "regime": eval_name, "model": m_name, **met})
            if eval_name == "test_2025_plus_tr2005":
                probs_test_2005[m_name] = p_ev
                fitted_models[m_name] = (mod, enc)

    # 2. Month-clustered paired bootstrap tests on test split (Train 2005-2022)
    y_te = test_df["y_decline_yoy"].to_numpy()
    dates_te = test_df["date"].to_numpy()
    boot_b_vs_a = month_cluster_bootstrap_diff(dates_te, y_te, probs_test_2005["Model_A"], probs_test_2005["Model_B_Full"])
    boot_b_vs_ctry = month_cluster_bootstrap_diff(dates_te, y_te, probs_test_2005["Model_B_CountryBCS"], probs_test_2005["Model_B_Full"])
    boot_b_vs_naive = month_cluster_bootstrap_diff(dates_te, y_te, probs_test_2005["Naive_Persistence"], probs_test_2005["Model_B_Full"])

    # Likelihood Ratio Test on Train 2005-2022 (Model A vs Model B Full, df = 6)
    ll_a = fitted_models["Model_A"][0].loglik_
    ll_b = fitted_models["Model_B_Full"][0].loglik_
    lrt_stat = 2.0 * (ll_b - ll_a)

    # 3. Expanding-Window Walk-Forward Backtest (from 2015)
    wf_rows = []
    wf_pooled_y = []
    wf_pooled_dates = []
    wf_pooled_probs: dict[str, list[np.ndarray]] = {k: [] for k in ["Naive_Persistence", "Model_A", "Model_B_Core", "Model_B_Full", "Model_B_CountryBCS"]}

    max_year = int(df["year"].max())
    for test_yr in range(2015, max_year + 1):
        tr_wf = df[df["year"] < test_yr]
        ev_wf = df[df["year"] == test_yr]
        y_w = ev_wf["y_decline_yoy"].to_numpy()
        wf_pooled_y.append(y_w)
        wf_pooled_dates.append(ev_wf["date"].to_numpy())

        pn = fit_and_predict_naive(tr_wf, ev_wf)
        wf_pooled_probs["Naive_Persistence"].append(pn)
        wf_rows.append({"horizon": horizon_label, "year": test_yr, "model": "Naive_Persistence", **compute_all_metrics(y_w, pn)})

        for m_name in ["Model_A", "Model_B_Core", "Model_B_Full", "Model_B_CountryBCS"]:
            pw, _, _ = fit_and_predict_logit(tr_wf, ev_wf, model_specs[m_name])
            wf_pooled_probs[m_name].append(pw)
            wf_rows.append({"horizon": horizon_label, "year": test_yr, "model": m_name, **compute_all_metrics(y_w, pw)})

    y_all_wf = np.concatenate(wf_pooled_y)
    dates_all_wf = np.concatenate(wf_pooled_dates)
    wf_probs_cat = {k: np.concatenate(v) for k, v in wf_pooled_probs.items()}
    for m_name, p_cat in wf_probs_cat.items():
        summary_rows.append({"horizon": horizon_label, "regime": "walk_forward_pooled_2015_plus", "model": m_name, **compute_all_metrics(y_all_wf, p_cat)})

    boot_wf_b_vs_a = month_cluster_bootstrap_diff(dates_all_wf, y_all_wf, wf_probs_cat["Model_A"], wf_probs_cat["Model_B_Full"])

    # 4. VIF & Coefficients table (Train 2005-2022)
    vif_a = compute_vif(train_2005, MODEL_A_NUM)
    vif_b_full = compute_vif(train_2005, MODEL_B_FULL_NUM)
    vif_b_low = compute_vif(train_2005, MODEL_B_LOW_VIF_NUM)

    coef_rows = []
    for m_name, vif_map in [("Model_A", vif_a), ("Model_B_Full", vif_b_full), ("Model_B_LowVIF", vif_b_low)]:
        mod, enc = fitted_models[m_name]
        assert mod.beta_ is not None and mod.cov_ is not None and enc.stds_ is not None
        se = np.sqrt(np.maximum(np.diag(mod.cov_), 1e-18))
        for idx, col_name in enumerate(enc.col_names_):
            if idx == 0 or col_name in enc.num_cols:
                b = float(mod.beta_[idx])
                s = float(se[idx])
                z = b / s if s > 0 else 0.0
                pval = math.erfc(abs(z) / math.sqrt(2.0))
                raw_sd = float(enc.stds_[idx - 1]) if idx > 0 else 1.0
                b_raw = b / raw_sd if idx > 0 else b
                coef_rows.append({
                    "horizon": horizon_label,
                    "model": m_name,
                    "variable": col_name,
                    "vif_train": vif_map.get(col_name, np.nan),
                    "beta_std": round(b, 4),
                    "se_std": round(s, 4),
                    "z_stat": round(z, 2),
                    "p_value": float(f"{pval:.3e}"),
                    "odds_ratio_per_1sd": round(math.exp(np.clip(b, -20, 20)), 4),
                    "odds_ratio_per_1unit": round(math.exp(np.clip(b_raw, -20, 20)), 4) if idx > 0 else np.nan,
                })

    # 5. Per-country & per-sector breakdown on test split (2025+)
    te_eval = test_df[["country", "sector", "y_decline_yoy"]].copy()
    te_eval["p_naive"] = probs_test_2005["Naive_Persistence"]
    te_eval["p_a"] = probs_test_2005["Model_A"]
    te_eval["p_b"] = probs_test_2005["Model_B_Full"]

    ctry_rows = []
    for c, grp in te_eval.groupby("country"):
        yt = grp["y_decline_yoy"].to_numpy()
        ma = compute_all_metrics(yt, grp["p_a"].to_numpy())
        mb = compute_all_metrics(yt, grp["p_b"].to_numpy())
        mn = compute_all_metrics(yt, grp["p_naive"].to_numpy())
        ctry_rows.append({
            "horizon": horizon_label,
            "country": c,
            "test_obs": len(grp),
            "y1_rate_pct": mb["y1_rate_pct"],
            "naive_acc_pct": mn["accuracy_pct"],
            "model_a_acc_pct": ma["accuracy_pct"],
            "model_b_acc_pct": mb["accuracy_pct"],
            "model_a_roc_auc": ma["roc_auc"],
            "model_b_roc_auc": mb["roc_auc"],
            "delta_auc_b_minus_a": round(mb["roc_auc"] - ma["roc_auc"], 4),
            "model_b_brier": mb["brier_score"],
            "model_b_ece_pp": mb["ece_pp"],
        })

    sec_rows = []
    for s, grp in te_eval.groupby("sector"):
        yt = grp["y_decline_yoy"].to_numpy()
        ma = compute_all_metrics(yt, grp["p_a"].to_numpy())
        mb = compute_all_metrics(yt, grp["p_b"].to_numpy())
        sec_rows.append({
            "horizon": horizon_label,
            "sector": s,
            "test_obs": len(grp),
            "y1_rate_pct": mb["y1_rate_pct"],
            "model_a_acc_pct": ma["accuracy_pct"],
            "model_b_acc_pct": mb["accuracy_pct"],
            "model_a_roc_auc": ma["roc_auc"],
            "model_b_roc_auc": mb["roc_auc"],
            "delta_auc_b_minus_a": round(mb["roc_auc"] - ma["roc_auc"], 4),
            "model_b_brier": mb["brier_score"],
        })

    cal_b_df, ece_b = calibration_bins(y_te, probs_test_2005["Model_B_Full"], n_bins=10)

    return {
        "summary_df": pd.DataFrame(summary_rows),
        "wf_df": pd.DataFrame(wf_rows),
        "coef_df": pd.DataFrame(coef_rows),
        "ctry_df": pd.DataFrame(ctry_rows),
        "sec_df": pd.DataFrame(sec_rows),
        "cal_b_df": cal_b_df,
        "test_df": test_df,
        "probs_test": probs_test_2005,
        "diagnostics": {
            "horizon": horizon_label,
            "total_rows": int(len(df)),
            "train_2005_2022_rows": int(len(train_2005)),
            "val_2023_2024_rows": int(len(val_df)),
            "test_2025_plus_rows": int(len(test_df)),
            "lrt_stat_b_vs_a_train": round(float(lrt_stat), 2),
            "boot_test_b_vs_a": boot_b_vs_a,
            "boot_test_b_vs_country_bcs": boot_b_vs_ctry,
            "boot_test_b_vs_naive": boot_b_vs_naive,
            "boot_wf_12yr_b_vs_a": boot_wf_b_vs_a,
            "calibration_test_model_b_ece_pp": ece_b,
            "calibration_test_model_b_bins": cal_b_df.to_dict(orient="records"),
            "vif_model_a": vif_a,
            "vif_model_b_full": vif_b_full,
            "vif_model_b_low_vif": vif_b_low,
        },
    }


def main() -> None:
    print("Running backtesting engine (nowcast h=0 and forecast h=1)...")
    res_h0 = run_horizon_backtest("nowcast_h0", PROCESSED_DIR / "panel_nowcast_h0.csv")
    res_h1 = run_horizon_backtest("forecast_h1", PROCESSED_DIR / "panel_forecast_h1.csv")

    summary_all = pd.concat([res_h0["summary_df"], res_h1["summary_df"]], ignore_index=True)
    wf_all = pd.concat([res_h0["wf_df"], res_h1["wf_df"]], ignore_index=True)
    coef_all = pd.concat([res_h0["coef_df"], res_h1["coef_df"]], ignore_index=True)
    ctry_all = pd.concat([res_h0["ctry_df"], res_h1["ctry_df"]], ignore_index=True)
    sec_all = pd.concat([res_h0["sec_df"], res_h1["sec_df"]], ignore_index=True)

    summary_all.to_csv(REPORTS_DIR / "backtest_summary.csv", index=False, encoding="utf-8-sig")
    wf_all.to_csv(REPORTS_DIR / "backtest_by_year.csv", index=False, encoding="utf-8-sig")
    coef_all.to_csv(REPORTS_DIR / "backtest_vif_and_coefficients.csv", index=False, encoding="utf-8-sig")
    ctry_all.to_csv(REPORTS_DIR / "backtest_by_country.csv", index=False, encoding="utf-8-sig")
    sec_all.to_csv(REPORTS_DIR / "backtest_by_sector.csv", index=False, encoding="utf-8-sig")

    diag = {"nowcast_h0": res_h0["diagnostics"], "forecast_h1": res_h1["diagnostics"]}
    (REPORTS_DIR / "backtest_diagnostics.json").write_text(json.dumps(diag, indent=2, ensure_ascii=False), encoding="utf-8")

    # Figures for h=0 (primary Nowcasting operational mode)
    plot_backtest_overview(
        res_h0["test_df"],
        res_h0["probs_test"],
        res_h0["wf_df"],
        FIGURES_DIR / "backtest_roc_pr_calibration.png",
    )
    plot_country_sector_backtest(
        res_h0["ctry_df"],
        res_h0["sec_df"],
        FIGURES_DIR / "backtest_country_sector_auc.png",
    )

    print("\nTest 2025+ results (Train 2005-2022):")
    cols_show = ["horizon", "model", "accuracy_pct", "precision_pct", "recall_pct", "f1_pct", "roc_auc", "pr_auc", "brier_score", "ece_pp"]
    print(summary_all[summary_all["regime"] == "test_2025_plus_tr2005"][cols_show].to_string(index=False))

    print("\nWalk-forward pooled results (from 2015):")
    print(summary_all[summary_all["regime"] == "walk_forward_pooled_2015_plus"][cols_show].to_string(index=False))

    print("\nTrain 2005-2022 vs Train 2010-2022 on Test 2025+ (h=0):")
    sub_cmp = summary_all[(summary_all["horizon"] == "nowcast_h0") & (summary_all["regime"].isin(["test_2025_plus_tr2005", "test_2025_plus_tr2010", "test_2025_plus_tr2005_2024"])) & (summary_all["model"].isin(["Model_A", "Model_B_Full"]))]
    print(sub_cmp[["regime", "model", "accuracy_pct", "roc_auc", "brier_score", "ece_pp"]].to_string(index=False))

    print("\nBootstrap and LRT diagnostics:")
    print(json.dumps({
        "h0_lrt": diag["nowcast_h0"]["lrt_stat_b_vs_a_train"],
        "h0_test_b_vs_a": diag["nowcast_h0"]["boot_test_b_vs_a"],
        "h0_test_b_vs_country_bcs": diag["nowcast_h0"]["boot_test_b_vs_country_bcs"],
        "h0_wf12_b_vs_a": diag["nowcast_h0"]["boot_wf_12yr_b_vs_a"],
        "h1_lrt": diag["forecast_h1"]["lrt_stat_b_vs_a_train"],
        "h1_test_b_vs_a": diag["forecast_h1"]["boot_test_b_vs_a"],
        "h1_wf12_b_vs_a": diag["forecast_h1"]["boot_wf_12yr_b_vs_a"],
    }, indent=2))


if __name__ == "__main__":
    main()
