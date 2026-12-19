#!/usr/bin/env python3
"""
Budowa oczyszczonych zbiorów panelowych (bez wycieku danych) dla 18 państw UE
i 24 działów przetwórstwa NACE Rev. 2 (370 kompletnych par >= 80%).

Wyjścia w data/processed/:
  - panel_nowcast_h0.csv    : panel historyczny do nowcastingu (h=0)
  - panel_forecast_h1.csv   : panel historyczny do prognozy z wyprzedzeniem (h=1)
  - live_inputs_latest.csv  : cechy bieżące dla najnowszego nieopublikowanego miesiąca IPI
"""

from __future__ import annotations

import gzip
import io
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
ECFIN_DIR = RAW_DIR / "ecfin"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"
COMMON_MATRIX_PATH = REPORTS_DIR / "matrices" / "common_sample_availability.csv"

APPROVED_COUNTRIES = [
    "AT", "BE", "BG", "CZ", "DK", "FI", "FR", "EL", "ES",
    "NL", "LT", "DE", "PL", "PT", "RO", "SE", "HU", "IT",
]
APPROVED_COUNTRIES_SET = set(APPROVED_COUNTRIES)
NACE24 = [f"C{i}" for i in range(10, 34)]
NACE24_SET = set(NACE24)

START_YM = "2005-01"
COMPLETENESS_THRESHOLD_PCT = 80.0


def detect_latest_ipi_month(ipi_ca: dict, min_countries: int = 10) -> str:
    """Wyznacza najnowszy miesiąc IPI opublikowany przez co najmniej min_countries państw."""
    countries_by_ym: dict[str, set[str]] = defaultdict(set)
    for (geo, _), vals in ipi_ca.items():
        for ym in vals:
            countries_by_ym[ym].add(geo)
    valid_months = sorted(ym for ym, geos in countries_by_ym.items() if len(geos) >= min_countries)
    if not valid_months:
        raise RuntimeError("Nie znaleziono wystarczającej liczby państw w danych IPI.")
    return valid_months[-1]


def ym_to_int(ym: str) -> int:
    return int(ym[:4]) * 12 + (int(ym[5:7]) - 1)


def int_to_ym(idx: int) -> str:
    y, m0 = divmod(idx, 12)
    return f"{y:04d}-{m0 + 1:02d}"


def shift_ym(ym: str, delta: int) -> str:
    return int_to_ym(ym_to_int(ym) + delta)


def month_range(start_ym: str, end_ym: str) -> list[str]:
    return [int_to_ym(i) for i in range(ym_to_int(start_ym), ym_to_int(end_ym) + 1)]


def parse_numeric_cell(cell: str) -> float | None:
    c = cell.strip()
    if not c or c.startswith(":"):
        return None
    try:
        return float(c.split()[0])
    except ValueError:
        return None


def load_eurostat_numeric(dataset: str, filt, key_fn) -> dict:
    out: dict = {}
    with gzip.open(RAW_DIR / f"{dataset}.tsv.gz", "rt", encoding="utf-8") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        dims = hdr[0].split("\\")[0].split(",")
        times = [t.strip() for t in hdr[1:]]
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            d = dict(zip(dims, parts[0].split(",")))
            if not filt(d):
                continue
            vals = {}
            for ym, cell in zip(times, parts[1:]):
                v = parse_numeric_cell(cell)
                if v is not None:
                    vals[ym] = v
            if vals:
                out[key_fn(d)] = vals
    return out


def load_ecfin_subsectors_numeric() -> dict[str, dict[tuple[str, str], dict[str, float]]]:
    questions = ("COF", "5", "2")
    out: dict[str, dict[tuple[str, str], dict[str, float]]] = {q: defaultdict(dict) for q in questions}
    zip_path = ECFIN_DIR / "industry_subsectors_sa_nace2.zip"
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open("industry_subsectors_sa_m_nace2.xlsx") as fobj:
            wb = openpyxl.load_workbook(io.BytesIO(fobj.read()), read_only=True, data_only=True)
            for div in range(10, 34):
                nace = f"C{div}"
                ws = wb[str(div)]
                it = ws.iter_rows(values_only=True)
                hdr = next(it)
                specs = []
                for idx, col in enumerate(hdr):
                    if idx == 0 or not col:
                        continue
                    toks = str(col).strip().split(".")
                    if len(toks) >= 4 and toks[1] in APPROVED_COUNTRIES_SET and toks[3] in questions:
                        specs.append((idx, toks[1], toks[3]))
                for row in it:
                    dt = row[0]
                    if dt is None:
                        continue
                    ym = dt.strftime("%Y-%m") if hasattr(dt, "strftime") else str(dt)[:7]
                    if not re.match(r"^\d{4}-\d{2}$", ym):
                        continue
                    for idx, geo, q in specs:
                        v = row[idx]
                        if v is None or v == "NA" or v == "":
                            continue
                        try:
                            out[q][(geo, nace)][ym] = float(v)
                        except (TypeError, ValueError):
                            pass
            wb.close()
    return out


def select_approved_pairs() -> list[tuple[str, str]]:
    """Select the 370 (country, sector) pairs from the 18 countries meeting the >=80% threshold."""
    mat = pd.read_csv(COMMON_MATRIX_PATH, index_col="country")
    pairs = []
    for c in APPROVED_COUNTRIES:
        for s in NACE24:
            if float(mat.loc[c, s]) >= COMPLETENESS_THRESHOLD_PCT:
                pairs.append((c, s))
    return pairs


def extract_feature_row(
    geo: str,
    sec: str,
    ym: str,
    ca: dict[str, float],
    sca: dict[str, float],
    pp: dict[str, float],
    sc_cof: dict[str, float],
    sc_q5: dict[str, float],
    sc_q2: dict[str, float],
    ct_ici: dict[str, float],
    ct_ipe: dict[str, float],
    ct_iob: dict[str, float],
    horizon: str,
    require_target: bool = True,
) -> dict[str, Any] | None:
    """Build one calendar-indexed feature (and optional target) row."""
    if horizon == "nowcast":
        ipi_off = 1  # latest IPI is t-1
        ppi_off = 1  # latest PPI is t-1
        bcs_off = 0  # latest BCS is t (published T-2 days)
    elif horizon == "forecast":
        ipi_off = 2  # latest IPI is t-2
        ppi_off = 2  # latest PPI is t-2
        bcs_off = 1  # latest BCS is t-1
    else:
        raise ValueError(f"Unknown horizon: {horizon}")

    ym_m12 = shift_ym(ym, -12)
    y_val: int | None = None
    target_yoy_pct: float | None = None
    if require_target:
        if ym not in ca or ym_m12 not in ca or ca[ym_m12] <= 0:
            return None
        y_val = 1 if ca[ym] < ca[ym_m12] else 0
        target_yoy_pct = 100.0 * (ca[ym] / ca[ym_m12] - 1.0)
    else:
        # Even for unlabeled live rows, base month t-12 must exist (published ~10-12m ago)
        if ym_m12 not in ca or ca[ym_m12] <= 0:
            return None

    # Calendar-indexed IPI lags; ym_m12 (t-12) is known 10-12 months ahead in both h=0 and h=1
    t_l1 = shift_ym(ym, -ipi_off)
    t_l2 = shift_ym(ym, -(ipi_off + 1))
    t_l3 = shift_ym(ym, -(ipi_off + 2))
    t_l12 = ym_m12
    t_yoy_base = shift_ym(ym, -(ipi_off + 12))
    win6_months = [shift_ym(ym, -(ipi_off + k)) for k in range(6)]

    if not all(m in sca for m in win6_months) or t_l12 not in sca or sca[t_l12] <= 0:
        return None
    if t_l1 not in ca or t_yoy_base not in ca or ca[t_yoy_base] <= 0 or sca[t_l2] <= 0:
        return None

    win6_vals = [sca[m] for m in win6_months]
    ipi_lag_1 = sca[t_l1]
    ipi_lag_3 = sca[t_l3]
    ipi_lag_12 = sca[t_l12]
    ipi_mom = 100.0 * (sca[t_l1] / sca[t_l2] - 1.0)
    ipi_yoy = 100.0 * (ca[t_l1] / ca[t_yoy_base] - 1.0)
    ipi_avg_3m = float(np.mean(win6_vals[:3]))
    ipi_avg_6m = float(np.mean(win6_vals))
    ipi_volatility_6m = float(np.std(win6_vals, ddof=1))
    if ipi_avg_6m <= 0:
        return None

    # Dimensionless, low-VIF engineered IPI features:
    # 1. ipi_carryover_pct: exact base-effect overhang (latest known SCA vs base month t-12 SCA)
    # 2. ipi_trend_3m_6m_pct: short-term momentum (3m rolling avg vs 6m rolling avg)
    # 3. ipi_cv_6m_pct: dimensionless 6-month volatility (coefficient of variation in %)
    ipi_carryover_pct = 100.0 * (ipi_lag_1 / ipi_lag_12 - 1.0)
    ipi_trend_3m_6m_pct = 100.0 * (ipi_avg_3m / ipi_avg_6m - 1.0)
    ipi_cv_6m_pct = 100.0 * (ipi_volatility_6m / ipi_avg_6m)

    naive_y_prev = 1 if ca[t_l1] < ca[t_yoy_base] else 0

    # Calendar-indexed PPI lags
    p0 = shift_ym(ym, -ppi_off)
    p1 = shift_ym(ym, -(ppi_off + 1))
    p12 = shift_ym(ym, -(ppi_off + 12))
    if p0 not in pp or p1 not in pp or p12 not in pp or pp[p1] <= 0 or pp[p12] <= 0:
        return None
    ppi_yoy = 100.0 * (pp[p0] / pp[p12] - 1.0)
    ppi_mom = 100.0 * (pp[p0] / pp[p1] - 1.0)

    # Sectoral BCS (DG ECFIN)
    b0 = shift_ym(ym, -bcs_off)
    b1 = shift_ym(ym, -(bcs_off + 1))
    if b0 not in sc_cof or b1 not in sc_cof or b0 not in sc_q5 or b0 not in sc_q2:
        return None
    ici_sec = sc_cof[b0]
    ici_sec_chg = sc_cof[b0] - sc_cof[b1]
    pe_sec = sc_q5[b0]
    ob_sec = sc_q2[b0]

    # Country-level BCS (Eurostat ei_bsin_m_r2)
    if b0 not in ct_ici or b1 not in ct_ici or b0 not in ct_ipe or b0 not in ct_iob:
        return None
    ici_ctry = ct_ici[b0]
    ici_ctry_chg = ct_ici[b0] - ct_ici[b1]
    pe_ctry = ct_ipe[b0]
    ob_ctry = ct_iob[b0]

    yr = int(ym[:4])
    mo = int(ym[5:7])
    if not require_target:
        split = "live"
    elif yr <= 2022:
        split = "train"
    elif yr <= 2024:
        split = "val"
    else:
        split = "test"

    return {
        "country": geo,
        "sector": sec,
        "date": ym,
        "year": yr,
        "month": mo,
        "split": split,
        "horizon_used": "nowcast_h0" if horizon == "nowcast" else "forecast_h1",
        "y_decline_yoy": y_val,
        "target_ipi_yoy_pct": round(target_yoy_pct, 4) if target_yoy_pct is not None else np.nan,
        "ipi_level_sca": round(sca[ym], 2) if (require_target and ym in sca) else np.nan,
        "naive_y_prev": naive_y_prev,
        "ipi_lag_1": round(ipi_lag_1, 4),
        "ipi_lag_3": round(ipi_lag_3, 4),
        "ipi_lag_12": round(ipi_lag_12, 4),
        "ipi_mom": round(ipi_mom, 4),
        "ipi_yoy": round(ipi_yoy, 4),
        "ipi_avg_3m": round(ipi_avg_3m, 4),
        "ipi_avg_6m": round(ipi_avg_6m, 4),
        "ipi_volatility_6m": round(ipi_volatility_6m, 4),
        "ipi_carryover_pct": round(ipi_carryover_pct, 4),
        "ipi_trend_3m_6m_pct": round(ipi_trend_3m_6m_pct, 4),
        "ipi_cv_6m_pct": round(ipi_cv_6m_pct, 4),
        "ppi_yoy": round(ppi_yoy, 4),
        "ppi_mom": round(ppi_mom, 4),
        "industry_confidence": round(ici_sec, 4),
        "industry_confidence_change": round(ici_sec_chg, 4),
        "production_expectations": round(pe_sec, 4),
        "order_books": round(ob_sec, 4),
        "country_industry_confidence": round(ici_ctry, 4),
        "country_industry_confidence_change": round(ici_ctry_chg, 4),
        "country_production_expectations": round(pe_ctry, 4),
        "country_order_books": round(ob_ctry, 4),
    }


def build_historical_panel(
    pairs: list[tuple[str, str]],
    ipi_ca: dict,
    ipi_sca: dict,
    ppi: dict,
    bcs_sec: dict,
    bcs_ctry: dict,
    horizon: str,
    end_ym: str,
) -> pd.DataFrame:
    months = month_range(START_YM, end_ym)
    rows = []
    for geo, sec in pairs:
        key = (geo, sec)
        ca = ipi_ca.get(key, {})
        sca = ipi_sca.get(key, {})
        pp = ppi.get(key, {})
        sc_cof = bcs_sec["COF"].get(key, {})
        sc_q5 = bcs_sec["5"].get(key, {})
        sc_q2 = bcs_sec["2"].get(key, {})
        ct_ici = bcs_ctry.get(("BS-ICI", geo), {})
        ct_ipe = bcs_ctry.get(("BS-IPE", geo), {})
        ct_iob = bcs_ctry.get(("BS-IOB", geo), {})
        for ym in months:
            r = extract_feature_row(
                geo, sec, ym, ca, sca, pp, sc_cof, sc_q5, sc_q2,
                ct_ici, ct_ipe, ct_iob, horizon=horizon, require_target=True,
            )
            if r is not None:
                rows.append(r)
    return pd.DataFrame(rows).sort_values(["date", "country", "sector"]).reset_index(drop=True)


def build_live_panel(
    pairs: list[tuple[str, str]],
    ipi_ca: dict,
    ipi_sca: dict,
    ppi: dict,
    bcs_sec: dict,
    bcs_ctry: dict,
    live_target_ym: str,
) -> pd.DataFrame:
    """
    Buduje zbiór bieżących cech (bez etykiety Y) dla najnowszego nieopublikowanego miesiąca IPI.
    Gdy dane IPI za t-1 są już dostępne, używa h=0; w przeciwnym razie przechodzi na h=1.
    """
    rows = []
    for geo, sec in pairs:
        key = (geo, sec)
        ca = ipi_ca.get(key, {})
        sca = ipi_sca.get(key, {})
        pp = ppi.get(key, {})
        sc_cof = bcs_sec["COF"].get(key, {})
        sc_q5 = bcs_sec["5"].get(key, {})
        sc_q2 = bcs_sec["2"].get(key, {})
        ct_ici = bcs_ctry.get(("BS-ICI", geo), {})
        ct_ipe = bcs_ctry.get(("BS-IPE", geo), {})
        ct_iob = bcs_ctry.get(("BS-IOB", geo), {})

        r = extract_feature_row(
            geo, sec, live_target_ym, ca, sca, pp, sc_cof, sc_q5, sc_q2,
            ct_ici, ct_ipe, ct_iob, horizon="nowcast", require_target=False,
        )
        if r is None:
            r = extract_feature_row(
                geo, sec, live_target_ym, ca, sca, pp, sc_cof, sc_q5, sc_q2,
                ct_ici, ct_ipe, ct_iob, horizon="forecast", require_target=False,
            )
        if r is not None:
            rows.append(r)

    return pd.DataFrame(rows).sort_values(["country", "sector"]).reset_index(drop=True)


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    pairs = select_approved_pairs()
    print(f"Approved configuration: {len(APPROVED_COUNTRIES)} countries, {len({s for _, s in pairs})} sectors, {len(pairs)} clean pairs")

    print("Loading Eurostat IPI (CA & SCA, I21), PPI (NSA, I21), Country BCS (ei_bsin_m_r2), and DG ECFIN Subsector BCS...")
    ipi_ca = load_eurostat_numeric(
        "sts_inpr_m",
        lambda d: d["geo"] in APPROVED_COUNTRIES_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "CA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    ipi_sca = load_eurostat_numeric(
        "sts_inpr_m",
        lambda d: d["geo"] in APPROVED_COUNTRIES_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "SCA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    ppi = load_eurostat_numeric(
        "sts_inpp_m",
        lambda d: d["geo"] in APPROVED_COUNTRIES_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    bcs_ctry = load_eurostat_numeric(
        "ei_bsin_m_r2",
        lambda d: d["geo"] in APPROVED_COUNTRIES_SET and d["s_adj"] == "SA" and d["indic"] in {"BS-ICI", "BS-IPE", "BS-IOB"},
        lambda d: (d["indic"], d["geo"]),
    )
    bcs_sec = load_ecfin_subsectors_numeric()

    latest_ipi_ym = detect_latest_ipi_month(ipi_ca, min_countries=10)
    live_target_ym = shift_ym(latest_ipi_ym, 1)
    print(f"Detected latest IPI month: {latest_ipi_ym} -> live target month: {live_target_ym}")

    for horizon, fname in [("nowcast", "panel_nowcast_h0.csv"), ("forecast", "panel_forecast_h1.csv")]:
        df = build_historical_panel(pairs, ipi_ca, ipi_sca, ppi, bcs_sec, bcs_ctry, horizon=horizon, end_ym=latest_ipi_ym)
        out_path = PROCESSED_DIR / fname
        df.to_csv(out_path, index=False)
        print(
            f"Saved {out_path.name}: rows={len(df):,}, countries={df['country'].nunique()}, "
            f"sectors={df['sector'].nunique()}, pairs={df.groupby(['country','sector']).ngroups}, "
            f"Y=1={100*df['y_decline_yoy'].mean():.2f}%, splits={df['split'].value_counts().to_dict()}"
        )

    live_df = build_live_panel(pairs, ipi_ca, ipi_sca, ppi, bcs_sec, bcs_ctry, live_target_ym=live_target_ym)
    live_path = PROCESSED_DIR / "live_inputs_latest.csv"
    live_df.to_csv(live_path, index=False)
    print(
        f"Saved {live_path.name} (target={live_target_ym}): rows={len(live_df):,}, "
        f"countries={live_df['country'].nunique()}, sectors={live_df['sector'].nunique()}, "
        f"horizons={live_df['horizon_used'].value_counts().to_dict()}"
    )

    # Oficjalny agregat przetwórstwa (sekcja C, SCA, 2021=100) wyłącznie do wykresu porównawczego gospodarek UE
    mfg_geos = APPROVED_COUNTRIES_SET | {"EU27_2020"}
    mfg_c = load_eurostat_numeric(
        "sts_inpr_m",
        lambda d: d["geo"] in mfg_geos and d["nace_r2"] == "C" and d["s_adj"] == "SCA" and d["unit"] == "I21",
        lambda d: d["geo"],
    )
    mfg_months = month_range("2015-01", latest_ipi_ym)
    mfg_rows = []
    for ym in mfg_months:
        row: dict[str, Any] = {"date": ym}
        for g in APPROVED_COUNTRIES + ["EU27_2020"]:
            val = mfg_c.get(g, {}).get(ym)
            row[g] = round(val, 2) if val is not None else np.nan
        mfg_rows.append(row)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    mfg_out = REPORTS_DIR / "production_levels_manufacturing_c.csv"
    pd.DataFrame(mfg_rows).to_csv(mfg_out, index=False, encoding="utf-8-sig")
    print(f"Saved {mfg_out.name}: months={len(mfg_rows)} (2015-01 .. {latest_ipi_ym})")


if __name__ == "__main__":
    main()
