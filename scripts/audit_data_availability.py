#!/usr/bin/env python3
"""
Audyt dostępności danych z Eurostatu (SDMX 2.1) i KE DG ECFIN (BCS)
dla 27 państw UE i 24 działów przemysłu przetwórczego NACE Rev. 2 (C10-C33).

Użycie:
    python scripts/audit_data_availability.py             # korzysta z cache w data/raw
    python scripts/audit_data_availability.py --download  # wymusza ponowne pobranie z API
    python scripts/audit_data_availability.py --offline   # offline mode using cached data/raw
"""

from __future__ import annotations

import argparse
import gzip
import html.parser
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
import pandas as pd


# Constants & Reference Mappings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
ECFIN_DIR = RAW_DIR / "ecfin"
REPORTS_DIR = PROJECT_ROOT / "reports"
MATRICES_DIR = REPORTS_DIR / "matrices"
FIGURES_DIR = REPORTS_DIR / "figures"

HTTP_HEADERS = {
    "User-Agent": "eiews-data-sync/1.0"
}

EUROSTAT_TSV_BASE = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data"
EUROSTAT_STATS_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
EUROSTAT_TOC_URL = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"
ECFIN_SUBSECTOR_PAGE = (
    "https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/"
    "business-and-consumer-surveys/download-business-and-consumer-survey-data/subsector-data_en"
)

# Exact 27 EU Member States (Eurostat & DG ECFIN codes; note Greece = EL vs ISO GR)
EU27_METADATA: dict[str, dict[str, str]] = {
    "AT": {"name_pl": "Austria", "name_en": "Austria", "iso2": "AT"},
    "BE": {"name_pl": "Belgia", "name_en": "Belgium", "iso2": "BE"},
    "BG": {"name_pl": "Bułgaria", "name_en": "Bulgaria", "iso2": "BG"},
    "HR": {"name_pl": "Chorwacja", "name_en": "Croatia", "iso2": "HR"},
    "CY": {"name_pl": "Cypr", "name_en": "Cyprus", "iso2": "CY"},
    "CZ": {"name_pl": "Czechy", "name_en": "Czechia", "iso2": "CZ"},
    "DK": {"name_pl": "Dania", "name_en": "Denmark", "iso2": "DK"},
    "EE": {"name_pl": "Estonia", "name_en": "Estonia", "iso2": "EE"},
    "FI": {"name_pl": "Finlandia", "name_en": "Finland", "iso2": "FI"},
    "FR": {"name_pl": "Francja", "name_en": "France", "iso2": "FR"},
    "EL": {"name_pl": "Grecja", "name_en": "Greece", "iso2": "GR"},
    "ES": {"name_pl": "Hiszpania", "name_en": "Spain", "iso2": "ES"},
    "NL": {"name_pl": "Holandia", "name_en": "Netherlands", "iso2": "NL"},
    "IE": {"name_pl": "Irlandia", "name_en": "Ireland", "iso2": "IE"},
    "LT": {"name_pl": "Litwa", "name_en": "Lithuania", "iso2": "LT"},
    "LU": {"name_pl": "Luksemburg", "name_en": "Luxembourg", "iso2": "LU"},
    "LV": {"name_pl": "Łotwa", "name_en": "Latvia", "iso2": "LV"},
    "MT": {"name_pl": "Malta", "name_en": "Malta", "iso2": "MT"},
    "DE": {"name_pl": "Niemcy", "name_en": "Germany", "iso2": "DE"},
    "PL": {"name_pl": "Polska", "name_en": "Poland", "iso2": "PL"},
    "PT": {"name_pl": "Portugalia", "name_en": "Portugal", "iso2": "PT"},
    "RO": {"name_pl": "Rumunia", "name_en": "Romania", "iso2": "RO"},
    "SK": {"name_pl": "Słowacja", "name_en": "Slovakia", "iso2": "SK"},
    "SI": {"name_pl": "Słowenia", "name_en": "Slovenia", "iso2": "SI"},
    "SE": {"name_pl": "Szwecja", "name_en": "Sweden", "iso2": "SE"},
    "HU": {"name_pl": "Węgry", "name_en": "Hungary", "iso2": "HU"},
    "IT": {"name_pl": "Włochy", "name_en": "Italy", "iso2": "IT"},
}
EU27_CODES: list[str] = list(EU27_METADATA.keys())
EU27_SET: set[str] = set(EU27_CODES)

# Exact 24 NACE Rev. 2 Manufacturing Divisions (C10–C33)
NACE24_METADATA: dict[str, dict[str, str]] = {
    "C10": {"name_pl": "Produkcja artykułów spożywczych", "name_en": "Manufacture of food products"},
    "C11": {"name_pl": "Produkcja napojów", "name_en": "Manufacture of beverages"},
    "C12": {"name_pl": "Produkcja wyrobów tytoniowych", "name_en": "Manufacture of tobacco products"},
    "C13": {"name_pl": "Produkcja wyrobów tekstylnych", "name_en": "Manufacture of textiles"},
    "C14": {"name_pl": "Produkcja odzieży", "name_en": "Manufacture of wearing apparel"},
    "C15": {"name_pl": "Produkcja skór i wyrobów skórzanych", "name_en": "Manufacture of leather and related products"},
    "C16": {"name_pl": "Przemysł drzewny", "name_en": "Manufacture of wood and products of wood and cork"},
    "C17": {"name_pl": "Produkcja papieru i wyrobów z papieru", "name_en": "Manufacture of paper and paper products"},
    "C18": {"name_pl": "Poligrafia i reprodukcja zapisanych nośników", "name_en": "Printing and reproduction of recorded media"},
    "C19": {"name_pl": "Produkcja koksu i produktów rafinacji ropy", "name_en": "Manufacture of coke and refined petroleum products"},
    "C20": {"name_pl": "Produkcja chemikaliów i wyrobów chemicznych", "name_en": "Manufacture of chemicals and chemical products"},
    "C21": {"name_pl": "Produkcja wyrobów farmaceutycznych", "name_en": "Manufacture of basic pharmaceutical products"},
    "C22": {"name_pl": "Produkcja wyrobów z gumy i tworzyw sztucznych", "name_en": "Manufacture of rubber and plastic products"},
    "C23": {"name_pl": "Produkcja wyrobów z pozostałych surowców niemetalicznych", "name_en": "Manufacture of other non-metallic mineral products"},
    "C24": {"name_pl": "Produkcja metali", "name_en": "Manufacture of basic metals"},
    "C25": {"name_pl": "Produkcja metalowych wyrobów gotowych", "name_en": "Manufacture of fabricated metal products"},
    "C26": {"name_pl": "Produkcja komputerów, wyrobów elektronicznych i optycznych", "name_en": "Manufacture of computer, electronic and optical products"},
    "C27": {"name_pl": "Produkcja urządzeń elektrycznych", "name_en": "Manufacture of electrical equipment"},
    "C28": {"name_pl": "Produkcja maszyn i urządzeń", "name_en": "Manufacture of machinery and equipment n.e.c."},
    "C29": {"name_pl": "Produkcja pojazdów samochodowych, przyczep i naczep", "name_en": "Manufacture of motor vehicles, trailers and semi-trailers"},
    "C30": {"name_pl": "Produkcja pozostałego sprzętu transportowego", "name_en": "Manufacture of other transport equipment"},
    "C31": {"name_pl": "Produkcja mebli", "name_en": "Manufacture of furniture"},
    "C32": {"name_pl": "Pozostała produkcja wyrobów", "name_en": "Other manufacturing"},
    "C33": {"name_pl": "Naprawa, konserwacja i instalowanie maszyn i urządzeń", "name_en": "Repair and installation of machinery and equipment"},
}
NACE24_CODES: list[str] = [f"C{i}" for i in range(10, 34)]
NACE24_SET: set[str] = set(NACE24_CODES)

PERIOD_STARTS: list[tuple[str, str]] = [
    ("2000-2026", "2000-01"),
    ("2005-2026", "2005-01"),
    ("2010-2026", "2010-01"),
    ("2012-2026", "2012-01"),
    ("2015-2026", "2015-01"),
    ("2018-2026", "2018-01"),
    ("2020-2026", "2020-01"),
]

# Known DG ECFIN documented methodological events / breaks from INFO sheet
ECFIN_METHODOLOGICAL_NOTES: dict[str, str] = {
    "EE": "Zawieszenie badań V–X 2026; wznowienie XI 2026 z przesunięciem poziomu na poziomie kraju, ale możliwym przerwaniem spójności podsektorów od V 2026.",
    "MT": "Tymczasowe zawieszenie badań BCS od V 2026 (zmiana instytutu partnerskiego).",
    "IE": "Tymczasowe wstrzymanie publikacji podsektorowych od II 2023 (dane krajowe ei_bsin_m_r2 publikowane dalej); zmiana instytutu V 2016.",
    "NL": "Od II 2026 włączono wcześniej poufne bilanse podsektorowe od VII 2023.",
    "IT": "Brak IV 2020 (lockdown COVID-19); korekta danych przemysłu I 2021–XII 2023 (II 2024); zmiana wag na wartość dodaną 2021.",
    "PT": "Nowa próba i backcasting V 2016 oraz V 2022; rewizja historyczna 1987–2002 (II 2026).",
    "FR": "Modyfikacja wag wtórnych INSEE IV 2016 (rewizja od 1990); korekta metodologii non-response V 2020.",
    "DE": "Rewizja danych historycznych Ifo IV–V 2018 (1991–2018).",
}


# Calendar & Classification Utilities

def ym_to_int(ym: str) -> int:
    """Convert 'YYYY-MM' string to integer month index."""
    y, m = int(ym[:4]), int(ym[5:7])
    return y * 12 + (m - 1)


def int_to_ym(idx: int) -> str:
    """Convert integer month index back to 'YYYY-MM'."""
    y, m0 = divmod(idx, 12)
    return f"{y:04d}-{m0 + 1:02d}"


def shift_ym(ym: str, delta_months: int) -> str:
    """Shift a 'YYYY-MM' string by delta_months calendar months."""
    return int_to_ym(ym_to_int(ym) + delta_months)


def month_range(start_ym: str, end_ym: str) -> list[str]:
    """Inclusive list of all calendar months between start_ym and end_ym."""
    return [int_to_ym(i) for i in range(ym_to_int(start_ym), ym_to_int(end_ym) + 1)]


def classify_availability(pct: float) -> str:
    """Classify completeness percentage into the 5 required audit tiers."""
    if pct >= 100.0 - 1e-9:
        return "100% (pełna)"
    if pct >= 95.0:
        return "95%-<100% (bardzo dobra)"
    if pct >= 80.0:
        return "80%-<95% (częściowa)"
    if pct > 0.0:
        return ">0%-<80% (niewystarczająca)"
    return "0% (brak danych)"


# Optional Live Download Module

class _HrefParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self.hrefs.append(v)


def _download_file(url: str, dest: Path, timeout: int = 240, retries: int = 3) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=HTTP_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                return {
                    "url": url,
                    "final_url": resp.geturl(),
                    "status": resp.status,
                    "bytes": len(data),
                    "downloaded_utc": datetime.now(timezone.utc).isoformat(),
                }
        except urllib.error.HTTPError as err:
            last_err = err
            if err.code in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
        except Exception as err:
            last_err = err
            if attempt + 1 < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
    assert last_err is not None
    raise last_err


def download_all_sources(force: bool = False) -> None:
    """Download required official files from Eurostat SDMX 2.1 and DG ECFIN."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ECFIN_DIR.mkdir(parents=True, exist_ok=True)

    datasets = ["sts_inpr_m", "sts_inpp_m", "sts_inppd_m", "sts_inppnd_m", "ei_bsin_m_r2"]
    for ds in datasets:
        tsv_dest = RAW_DIR / f"{ds}.tsv.gz"
        if force or not tsv_dest.exists():
            url = f"{EUROSTAT_TSV_BASE}/{ds}?format=TSV&compressed=true"
            print(f"[DOWNLOAD] {ds} -> {tsv_dest.name}")
            _download_file(url, tsv_dest)
        meta_dest = RAW_DIR / f"{ds}_meta.json"
        if force or not meta_dest.exists():
            url = f"{EUROSTAT_STATS_BASE}/{ds}?geo=DE&lastTimePeriod=1&lang=EN"
            _download_file(url, meta_dest, timeout=60)

    toc_dest = RAW_DIR / "eurostat_toc.txt"
    if force or not toc_dest.exists():
        print("[DOWNLOAD] Eurostat TOC")
        _download_file(EUROSTAT_TOC_URL, toc_dest, timeout=120)

    sa_zip = ECFIN_DIR / "industry_subsectors_sa_nace2.zip"
    nsa_zip = ECFIN_DIR / "industry_subsectors_nsa_nace2.zip"
    if force or not sa_zip.exists() or not nsa_zip.exists():
        print("[DOWNLOAD] Discovering DG ECFIN subsector archive URLs...")
        page_dest = RAW_DIR / "ecfin_bcs_subsector.html"
        _download_file(ECFIN_SUBSECTOR_PAGE, page_dest, timeout=60)
        parser = _HrefParser()
        parser.feed(page_dest.read_text(encoding="utf-8", errors="replace"))
        for href in parser.hrefs:
            abs_url = urllib.parse.urljoin(ECFIN_SUBSECTOR_PAGE, href)
            if abs_url.endswith("industry_subsectors_sa_nace2.zip"):
                time.sleep(1.5)
                print(f"[DOWNLOAD] DG ECFIN SA subsectors -> {sa_zip.name}")
                _download_file(abs_url, sa_zip)
            elif abs_url.endswith("industry_subsectors_nsa_nace2.zip"):
                time.sleep(1.5)
                print(f"[DOWNLOAD] DG ECFIN NSA subsectors -> {nsa_zip.name}")
                _download_file(abs_url, nsa_zip)


# Parsing Functions (Preserving Original Flags & Distinguishing Missingness)

def parse_eurostat_cell(cell: str) -> tuple[float | None, str]:
    """
    Parse a single Eurostat SDMX 2.1 TSV cell into (numeric_value_or_None, flag_string).
    Missing cells begin with ':' and may carry confidentiality/status flags like ': @C' or ': @N'.
    Numeric cells may carry flags like '102.4 p', '98.1 b', '95.2 de'.
    """
    c = cell.strip()
    if not c or c == ":":
        return None, ""
    parts = c.split()
    if parts[0] == ":":
        flag = " ".join(parts[1:]) if len(parts) > 1 else ""
        return None, flag
    try:
        val = float(parts[0])
    except ValueError:
        return None, c
    flag = " ".join(parts[1:]) if len(parts) > 1 else ""
    return val, flag


def load_eurostat_tsv(
    dataset_code: str,
    filter_fn,
    key_fn,
) -> tuple[list[str], dict[Any, dict[str, tuple[float | None, str]]], int]:
    """
    Stream a compressed Eurostat TSV file and extract matching series.
    Returns (all_time_columns, series_dict[key][ym] = (val, flag), duplicate_key_count).
    """
    path = RAW_DIR / f"{dataset_code}.tsv.gz"
    series: dict[Any, dict[str, tuple[float | None, str]]] = {}
    duplicates = 0

    with gzip.open(path, "rt", encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        dims = header[0].split("\\")[0].split(",")
        times = [t.strip() for t in header[1:]]

        for line in fh:
            parts = line.rstrip("\n").split("\t")
            dim_vals = dict(zip(dims, parts[0].split(",")))
            if not filter_fn(dim_vals):
                continue
            key = key_fn(dim_vals)
            if key in series:
                duplicates += 1
            row_map: dict[str, tuple[float | None, str]] = {}
            for ym, raw_cell in zip(times, parts[1:]):
                val, flg = parse_eurostat_cell(raw_cell)
                if val is not None or flg != "":
                    row_map[ym] = (val, flg)
            series[key] = row_map

    return times, series, duplicates


def load_ecfin_subsectors(
    zip_path: Path,
    member_name: str,
    questions: tuple[str, ...] = ("COF", "5", "2"),
) -> tuple[list[str], dict[str, dict[tuple[str, str], dict[str, tuple[float | None, str]]]], int]:
    """
    Parse DG ECFIN industry subsectors monthly workbook (.xlsx inside .zip).
    Returns:
        all_months: sorted list of 'YYYY-MM' strings
        data[question][(geo, nace_code)][ym] = (float_val, '')
        duplicate_count: number of duplicate (question, geo, nace, ym) entries
    """
    data: dict[str, dict[tuple[str, str], dict[str, tuple[float | None, str]]]] = {
        q: defaultdict(dict) for q in questions
    }
    all_months_set: set[str] = set()
    duplicates = 0

    with zipfile.ZipFile(zip_path) as zf:
        with zf.open(member_name) as fobj:
            wb = openpyxl.load_workbook(io.BytesIO(fobj.read()), read_only=True, data_only=True)
            for div_num in range(10, 34):
                sheet_name = str(div_num)
                nace_code = f"C{div_num}"
                ws = wb[sheet_name]
                rows_iter = ws.iter_rows(values_only=True)
                header = next(rows_iter)

                col_specs: list[tuple[int, str, str]] = []
                for idx, col_name in enumerate(header):
                    if idx == 0 or not col_name:
                        continue
                    tokens = str(col_name).strip().split(".")
                    # Format: INDU.<GEO>.<NACE2>.<Q>.<ANS>.M
                    if len(tokens) >= 4:
                        geo = tokens[1]
                        q = tokens[3]
                        if geo in EU27_SET and q in questions:
                            col_specs.append((idx, geo, q))

                for row in rows_iter:
                    dt = row[0]
                    if dt is None:
                        continue
                    ym = dt.strftime("%Y-%m") if hasattr(dt, "strftime") else str(dt)[:7]
                    if not re.match(r"^\d{4}-\d{2}$", ym):
                        continue
                    all_months_set.add(ym)
                    for idx, geo, q in col_specs:
                        v = row[idx]
                        if v is None or v == "NA" or v == "":
                            continue
                        try:
                            fval = float(v)
                        except (TypeError, ValueError):
                            continue
                        key = (geo, nace_code)
                        if ym in data[q][key]:
                            duplicates += 1
                        data[q][key][ym] = (fval, "")
            wb.close()

    return sorted(all_months_set), data, duplicates


# Series-Level Quality & Gap Metrics (Section 8.2)

def compute_series_metrics(
    series_map: dict[str, tuple[float | None, str]] | None,
    window_months: list[str],
    dataset_name: str,
    indicator_name: str,
    granularity: str,
    country: str,
    sector: str,
    duplicate_obs: int = 0,
    extra_notes: str = "",
) -> dict[str, Any]:
    """Compute completeness, gap, flag, and missing-reason diagnostics for one series."""
    expected = len(window_months)
    if series_map is None:
        return {
            "dataset": dataset_name,
            "indicator": indicator_name,
            "granularity": granularity,
            "country": country,
            "sector": sector,
            "expected_obs": expected,
            "available_obs": 0,
            "missing_obs": expected,
            "completeness_pct": 0.0,
            "availability_class": classify_availability(0.0),
            "first_month_overall": "",
            "first_month_in_window": "",
            "last_month_in_window": "",
            "num_internal_gaps": 0,
            "max_internal_gap_months": 0,
            "trailing_unpublished_obs": 0,
            "historical_missing_obs": expected,
            "confidential_obs": 0,
            "not_applicable_obs": 0,
            "provisional_obs": 0,
            "estimated_obs": 0,
            "definition_differs_obs": 0,
            "break_obs": 0,
            "low_reliability_obs": 0,
            "imputed_obs": 0,
            "duplicate_obs": duplicate_obs,
            "missing_reason_category": "Brak szeregu w źródle (wyłączenie małych państw EBS / brak sektora)",
            "methodological_notes": extra_notes,
        }

    all_valid_months = sorted(ym for ym, (v, _) in series_map.items() if v is not None)
    first_overall = all_valid_months[0] if all_valid_months else ""

    valid_in_win: list[str] = []
    conf_cnt = 0
    not_app_cnt = 0
    prov_cnt = 0
    est_cnt = 0
    def_diff_cnt = 0
    break_cnt = 0
    low_rel_cnt = 0
    imp_cnt = 0

    for ym in window_months:
        val, flg = series_map.get(ym, (None, ""))
        if "@C" in flg:
            conf_cnt += 1
        if "@N" in flg:
            not_app_cnt += 1
        # Letter flags (strip @C/@N tokens before letter checks)
        clean_flg = flg.replace("@C", "").replace("@N", "")
        if "p" in clean_flg:
            prov_cnt += 1
        if "e" in clean_flg:
            est_cnt += 1
        if "d" in clean_flg:
            def_diff_cnt += 1
        if "b" in clean_flg:
            break_cnt += 1
        if "u" in clean_flg:
            low_rel_cnt += 1
        if "i" in clean_flg:
            imp_cnt += 1

        if val is not None:
            valid_in_win.append(ym)

    avail = len(valid_in_win)
    missing = expected - avail
    pct = round(100.0 * avail / expected, 2) if expected > 0 else 0.0

    first_win = valid_in_win[0] if valid_in_win else ""
    last_win = valid_in_win[-1] if valid_in_win else ""

    # Count internal gaps between first_win and last_win
    num_gaps = 0
    max_gap = 0
    trailing_unpub = 0
    hist_missing = 0

    if avail > 0:
        f_idx = window_months.index(first_win)
        l_idx = window_months.index(last_win)
        valid_set = set(valid_in_win)
        cur_gap = 0
        for ym in window_months[f_idx : l_idx + 1]:
            if ym not in valid_set:
                cur_gap += 1
            else:
                if cur_gap > 0:
                    num_gaps += 1
                    max_gap = max(max_gap, cur_gap)
                    cur_gap = 0
        # Trailing missing after last_win (excluding explicit @C/@N)
        for ym in window_months[l_idx + 1 :]:
            _, flg = series_map.get(ym, (None, ""))
            if "@C" not in flg and "@N" not in flg:
                trailing_unpub += 1
        # Remaining non-flagged missing (leading before first_win + internal unflagged)
        for idx_m, ym in enumerate(window_months):
            if ym in valid_set:
                continue
            _, flg = series_map.get(ym, (None, ""))
            if "@C" in flg or "@N" in flg:
                continue
            if idx_m <= l_idx:
                hist_missing += 1
    else:
        hist_missing = max(0, missing - conf_cnt - not_app_cnt)

    # Categorize primary reason for missingness
    if missing == 0:
        reason = "Pełna dostępność (brak braków)"
    elif avail == 0:
        if conf_cnt > 0 and conf_cnt >= not_app_cnt:
            reason = "Dane poufne (@C)"
        elif not_app_cnt > 0:
            reason = "Brak działalności / nie dotyczy (@N)"
        else:
            reason = "Brak danych historycznych / brak szeregu w oknie"
    elif trailing_unpub == missing and trailing_unpub <= 3:
        reason = "Opóźnienie publikacji (dane jeszcze nieopublikowane)"
    elif trailing_unpub > 3 and hist_missing == 0 and conf_cnt == 0:
        reason = "Zawieszenie lub zakończenie publikacji szeregu"
    elif conf_cnt > 0:
        reason = "Częściowa poufność danych (@C)"
    elif not_app_cnt > 0:
        reason = "Częściowo nie dotyczy (@N)"
    else:
        reason = "Luki lub późniejszy start szeregu historycznego"

    notes = extra_notes
    if break_cnt > 0:
        notes = (notes + "; " if notes else "") + f"Flaga przerwania szeregu 'b' ({break_cnt} obs.)"
    if def_diff_cnt > 0:
        notes = (notes + "; " if notes else "") + f"Różnica definicji 'd' ({def_diff_cnt} obs.)"

    return {
        "dataset": dataset_name,
        "indicator": indicator_name,
        "granularity": granularity,
        "country": country,
        "sector": sector,
        "expected_obs": expected,
        "available_obs": avail,
        "missing_obs": missing,
        "completeness_pct": pct,
        "availability_class": classify_availability(pct),
        "first_month_overall": first_overall,
        "first_month_in_window": first_win,
        "last_month_in_window": last_win,
        "num_internal_gaps": num_gaps,
        "max_internal_gap_months": max_gap,
        "trailing_unpublished_obs": trailing_unpub,
        "historical_missing_obs": hist_missing,
        "confidential_obs": conf_cnt,
        "not_applicable_obs": not_app_cnt,
        "provisional_obs": prov_cnt,
        "estimated_obs": est_cnt,
        "definition_differs_obs": def_diff_cnt,
        "break_obs": break_cnt,
        "low_reliability_obs": low_rel_cnt,
        "imputed_obs": imp_cnt,
        "duplicate_obs": duplicate_obs,
        "missing_reason_category": reason,
        "methodological_notes": notes,
    }


# Feature / Model Availability & Class Distribution (Strict Calendar Lagging)

def extract_numeric(series_dict: dict[Any, dict[str, tuple[float | None, str]]]) -> dict[Any, dict[str, float]]:
    """Strip flags and missing values, keeping valid float observations."""
    out: dict[Any, dict[str, float]] = {}
    for k, m in series_dict.items():
        clean = {ym: v for ym, (v, _) in m.items() if v is not None}
        if clean:
            out[k] = clean
    return out


def evaluate_model_observation(
    geo: str,
    sector: str,
    ym: str,
    ipi_ca: dict[tuple[str, str], dict[str, float]],
    ipi_sca: dict[tuple[str, str], dict[str, float]],
    ppi: dict[tuple[str, str], dict[str, float]],
    bcs_sec_cof: dict[tuple[str, str], dict[str, float]],
    bcs_sec_q5: dict[tuple[str, str], dict[str, float]],
    bcs_sec_q2: dict[tuple[str, str], dict[str, float]],
    bcs_ctry_ici: dict[str, dict[str, float]],
    bcs_ctry_ipe: dict[str, dict[str, float]],
    bcs_ctry_iob: dict[str, dict[str, float]],
    horizon: str = "nowcast",
) -> dict[str, Any]:
    """
    Calendar-indexed eligibility check for one (geo, sector, ym) observation.
    No row shifting: every lag uses calendar month arithmetic.

    Horizons:
      - 'nowcast' (h=0, origin ~mid-month t+1, ~30 days before official IPI_t release):
          IPI available up to t-1, PPI up to t-1, BCS available for t (released T-2 days).
      - 'forecast' (h=1, origin end of month t-1, before month t starts, ~45 days before IPI_t):
          IPI available up to t-2, PPI up to t-2, BCS available up to t-1.
    """
    key = (geo, sector)
    ca = ipi_ca.get(key, {})
    sca = ipi_sca.get(key, {})
    pp = ppi.get(key, {})

    ym_m12 = shift_ym(ym, -12)
    has_raw_ipi = ym in ca
    has_target = (ym in ca) and (ym_m12 in ca)
    y_val = (1 if ca[ym] < ca[ym_m12] else 0) if has_target else None

    if horizon == "nowcast":
        ipi_lag_offset = 1   # latest IPI is t-1
        ppi_lag_offset = 1   # latest PPI (EU-uniform) is t-1
        bcs_lag_offset = 0   # latest BCS is t
    else:
        ipi_lag_offset = 2   # latest IPI is t-2
        ppi_lag_offset = 2   # latest PPI is t-2
        bcs_lag_offset = 1   # latest BCS is t-1

    # Model A requirements (calendar-based):
    # - rolling 6m SCA window: t - offset down to t - offset - 5 (covers lag_1/lag_2, lag_3, mom, avg_3m, avg_6m, vol_6m)
    # - lag_12 SCA: t - (11 + offset) -> t-12 for nowcast, t-13 for forecast
    # - ipi_yoy on CA: t - offset and t - offset - 12
    need_sca = [shift_ym(ym, -(ipi_lag_offset + k)) for k in range(6)] + [shift_ym(ym, -(11 + ipi_lag_offset))]
    need_ca_yoy = [shift_ym(ym, -ipi_lag_offset), shift_ym(ym, -(ipi_lag_offset + 12))]
    has_model_a_feats = all(m in sca for m in need_sca) and all(m in ca for m in need_ca_yoy)
    has_model_a = has_target and has_model_a_feats

    # PPI requirements:
    # - ppi_yoy: PPI(t - ppi_lag) and PPI(t - ppi_lag - 12)
    # - ppi_mom: PPI(t - ppi_lag) and PPI(t - ppi_lag - 1)
    p0 = shift_ym(ym, -ppi_lag_offset)
    p1 = shift_ym(ym, -(ppi_lag_offset + 1))
    p12 = shift_ym(ym, -(ppi_lag_offset + 12))
    has_ppi_yoy = (p0 in pp) and (p12 in pp)
    has_ppi_full = has_ppi_yoy and (p1 in pp)

    # Sectoral BCS requirements (DG ECFIN subsectors):
    b0 = shift_ym(ym, -bcs_lag_offset)
    b1 = shift_ym(ym, -(bcs_lag_offset + 1))
    sc_cof = bcs_sec_cof.get(key, {})
    sc_q5 = bcs_sec_q5.get(key, {})
    sc_q2 = bcs_sec_q2.get(key, {})
    has_sec_ici = b0 in sc_cof
    has_sec_bcs_full = (b0 in sc_cof) and (b1 in sc_cof) and (b0 in sc_q5) and (b0 in sc_q2)

    # Country-level BCS requirements (Eurostat ei_bsin_m_r2):
    ct_ici = bcs_ctry_ici.get(geo, {})
    ct_ipe = bcs_ctry_ipe.get(geo, {})
    ct_iob = bcs_ctry_iob.get(geo, {})
    has_ctry_ici = b0 in ct_ici
    has_ctry_bcs_full = (b0 in ct_ici) and (b1 in ct_ici) and (b0 in ct_ipe) and (b0 in ct_iob)

    return {
        "has_raw_ipi": has_raw_ipi,
        "has_target": has_target,
        "y": y_val,
        "model_a": has_model_a,
        "model_b_core_sec": has_model_a and has_ppi_yoy and has_sec_ici,
        "model_b_full_sec": has_model_a and has_ppi_full and has_sec_bcs_full,
        "model_b_core_ctry": has_model_a and has_ppi_yoy and has_ctry_ici,
        "model_b_full_ctry": has_model_a and has_ppi_full and has_ctry_bcs_full,
        "ppi_full": has_ppi_full,
        "sec_bcs_full": has_sec_bcs_full,
        "ctry_bcs_full": has_ctry_bcs_full,
    }


# Visualization Helpers (200 DPI Publication-Quality Matplotlib Charts)

def plot_availability_heatmap(
    matrix_df: pd.DataFrame,
    title: str,
    subtitle: str,
    output_path: Path,
) -> None:
    """Plot a crisp 27x24 country-by-sector availability heatmap using the 5-tier scale."""
    fig, ax = plt.subplots(figsize=(16.5, 10.5), dpi=200)
    data = matrix_df.values.astype(float)

    # Discrete 5-tier colormap matching Section 8.3 classification
    cmap = mcolors.ListedColormap(["#ECEFF1", "#EF9A9A", "#FFE082", "#81C784", "#1B5E20"])
    bounds = [-0.01, 0.0001, 80.0, 95.0, 99.9999, 100.01]
    norm = mcolors.BoundaryNorm(bounds, cmap.N)

    ax.imshow(data, cmap=cmap, norm=norm, aspect="auto")

    # Grid lines between cells
    ax.set_xticks(np.arange(len(matrix_df.columns)))
    ax.set_yticks(np.arange(len(matrix_df.index)))
    ax.set_xticklabels(matrix_df.columns, fontsize=9, fontweight="bold")
    y_labels = [f"{c} ({EU27_METADATA[c]['name_pl']})" for c in matrix_df.index]
    ax.set_yticklabels(y_labels, fontsize=8.5)
    ax.set_xticks(np.arange(-0.5, len(matrix_df.columns), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(matrix_df.index), 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)

    # Annotate percentages
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            val = data[i, j]
            txt = "0" if val == 0 else ("100" if val >= 99.95 else f"{val:.0f}")
            color = "white" if val >= 99.95 else ("#607D8B" if val == 0 else "#1A1A1A")
            ax.text(j, i, txt, ha="center", va="center", fontsize=7.0, color=color, fontweight="bold" if val >= 95 else "normal")

    # Legend patches for the 5 exact tiers
    legend_items = [
        plt.Rectangle((0, 0), 1, 1, facecolor="#1B5E20", edgecolor="gray", label="100% - pełna dostępność"),
        plt.Rectangle((0, 0), 1, 1, facecolor="#81C784", edgecolor="gray", label="95%-<100% - bardzo dobra"),
        plt.Rectangle((0, 0), 1, 1, facecolor="#FFE082", edgecolor="gray", label="80%-<95% - częściowa"),
        plt.Rectangle((0, 0), 1, 1, facecolor="#EF9A9A", edgecolor="gray", label=">0%-<80% - niewystarczająca"),
        plt.Rectangle((0, 0), 1, 1, facecolor="#ECEFF1", edgecolor="gray", label="0% - brak danych"),
    ]
    ax.legend(
        handles=legend_items,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.055),
        ncol=5,
        frameon=True,
        fontsize=8.5,
    )

    fig.suptitle(title, fontsize=13.5, fontweight="bold", y=0.975)
    ax.set_title(subtitle, fontsize=9.5, color="#455A64", pad=12)
    ax.set_xlabel("Dział NACE Rev. 2 (przetwórstwo przemysłowe C10–C33)", fontsize=10, labelpad=8)
    ax.set_ylabel("Państwo członkowskie UE-27", fontsize=10, labelpad=8)

    plt.tight_layout(rect=[0, 0.04, 1, 0.945])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_country_completeness(country_df: pd.DataFrame, output_path: Path) -> None:
    """Horizontal bar comparison of completeness across all 27 EU countries."""
    df = country_df.sort_values("common_sample_completeness_pct", ascending=True).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(13.5, 10.5), dpi=200)

    y = np.arange(len(df))
    h = 0.20
    ax.barh(y + 1.5 * h, df["ipi_completeness_pct"], height=h, color="#1565C0", label="IPI (sts_inpr_m, I21)")
    ax.barh(y + 0.5 * h, df["ppi_completeness_pct"], height=h, color="#00897B", label="PPI total (sts_inpp_m, I21)")
    ax.barh(y - 0.5 * h, df["ici_sectoral_completeness_pct"], height=h, color="#F9A825", label="ICI podsektorowy (DG ECFIN SA)")
    ax.barh(y - 1.5 * h, df["common_sample_completeness_pct"], height=h, color="#C62828", label="Wspólny zbiór Model A/B (Nowcast)")

    labels = [f"{r['country']} - {r['country_name_pl']}" for _, r in df.iterrows()]
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.8)
    ax.set_xlim(0, 120)
    ax.axvline(80, color="#78909C", linestyle="--", linewidth=1.0, alpha=0.8)
    ax.axvline(95, color="#2E7D32", linestyle=":", linewidth=1.0, alpha=0.8)
    ax.grid(axis="x", alpha=0.3)

    for idx, r in df.iterrows():
        cs = r["common_sample_completeness_pct"]
        ax.text(max(cs, r["ici_sectoral_completeness_pct"], r["ipi_completeness_pct"], r["ppi_completeness_pct"]) + 1.2, idx, f"Wspólny: {cs:.1f}%", va="center", fontsize=7.6, color="#37474F")

    ax.set_xlabel("Kompletność danych w oknie od 2010-01 (%)", fontsize=10)
    ax.set_title("Kompletność danych przemysłowych według 27 państw UE (działy NACE C10–C33)", fontsize=13, fontweight="bold", pad=14)
    ax.legend(loc="lower right", frameon=True, fontsize=8.8)

    plt.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_sector_completeness(sector_df: pd.DataFrame, output_path: Path) -> None:
    """Horizontal bar comparison of completeness across all 24 NACE divisions C10–C33."""
    df = sector_df.sort_values("common_sample_completeness_pct", ascending=True).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(14.5, 10.5), dpi=200)

    y = np.arange(len(df))
    h = 0.20
    ax.barh(y + 1.5 * h, df["ipi_completeness_pct"], height=h, color="#1565C0", label="IPI (27 państw)")
    ax.barh(y + 0.5 * h, df["ppi_completeness_pct"], height=h, color="#00897B", label="PPI total (27 państw)")
    ax.barh(y - 0.5 * h, df["ici_sectoral_completeness_pct"], height=h, color="#F9A825", label="ICI podsektorowy (27 państw)")
    ax.barh(y - 1.5 * h, df["common_sample_completeness_pct"], height=h, color="#C62828", label="Wspólny zbiór Model A/B (27 państw)")

    def _short(name: str, limit: int = 36) -> str:
        return name if len(name) <= limit else name[: limit - 1].rstrip() + "…"

    labels = [f"{r['sector']} - {_short(r['sector_name_pl'])}" for _, r in df.iterrows()]
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.4)
    ax.set_xlim(0, 134)
    ax.axvline(50, color="#B0BEC5", linestyle="--", linewidth=0.9)
    ax.axvline(74.1, color="#1565C0", linestyle=":", linewidth=1.0, alpha=0.7, label="Maks. teoretyczne dla 20/27 państw (74,1%)")
    ax.grid(axis="x", alpha=0.3)

    for idx, r in df.iterrows():
        ax.text(
            max(r["ici_sectoral_completeness_pct"], r["ipi_completeness_pct"], r["ppi_completeness_pct"]) + 1.2,
            idx,
            f"Wspólny: {r['common_sample_completeness_pct']:.1f}% ({int(r['common_sample_active_countries'])}/27)",
            va="center",
            fontsize=7.4,
            color="#37474F",
        )

    ax.set_xlabel("Kompletność względem wszystkich 27 państw UE w oknie od 2010 r. (%)", fontsize=10)
    ax.set_title("Ranking kompletności wszystkich 24 działów NACE Rev. 2 (C10–C33)", fontsize=13, fontweight="bold", pad=14)
    ax.legend(loc="lower right", frameon=True, fontsize=8.5)

    plt.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_period_comparison(period_df: pd.DataFrame, output_path: Path) -> None:
    """Two-panel comparison across the 7 historical time windows."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=200)

    x = np.arange(len(period_df))
    w = 0.25
    ax1.bar(x - w, period_df["model_a_nowcast_obs"] / 1000.0, width=w, color="#1565C0", label="Model A (Nowcast h=0)")
    ax1.bar(x, period_df["model_b_full_sec_nowcast_obs"] / 1000.0, width=w, color="#C62828", label="Model B pełny (BCS podsektorowy)")
    ax1.bar(x + w, period_df["model_b_full_ctry_nowcast_obs"] / 1000.0, width=w, color="#00897B", label="Model B pełny (BCS krajowy)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(period_df["period"], rotation=25, fontsize=9)
    ax1.set_ylabel("Liczba użytecznych obserwacji (tys.)", fontsize=10)
    ax1.set_title("Liczebność prób modeli w zależności od okna czasowego", fontsize=11.5, fontweight="bold")
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend(fontsize=8.2)
    for i, r in period_df.iterrows():
        ax1.text(
            i,
            r["model_b_full_sec_nowcast_obs"] / 1000.0 + 1.8,
            f"{r['model_b_full_sec_nowcast_obs']/1000:.1f}k",
            ha="center",
            fontsize=7.2,
            color="#8E0000",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.85),
        )

    ax2.plot(x, period_df["ipi_completeness_pct"], marker="o", linewidth=2.2, color="#1565C0", label="IPI (sts_inpr_m)")
    ax2.plot(x, period_df["ppi_completeness_pct"], marker="s", linewidth=2.2, color="#00897B", label="PPI total (sts_inpp_m)")
    ax2.plot(x, period_df["ici_sectoral_completeness_pct"], marker="^", linewidth=2.2, color="#F9A825", label="ICI podsektorowy (DG ECFIN)")
    ax2.plot(x, period_df["common_sample_completeness_pct"], marker="D", linewidth=2.2, color="#C62828", label="Wspólny zbiór Model A/B")
    ax2.set_xticks(x)
    ax2.set_xticklabels(period_df["period"], rotation=25, fontsize=9)
    ax2.set_ylim(0, 100)
    ax2.set_ylabel("Kompletność względem 27×24 kombinacji (%)", fontsize=10)
    ax2.set_title("Kompletność danych według horyzontu historycznego", fontsize=11.5, fontweight="bold")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8.2)

    fig.suptitle("Porównanie zakresów czasowych (start od 2000 r. vs 2020 r.)", fontsize=13.5, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_class_distribution(class_df: pd.DataFrame, output_path: Path) -> None:
    """Plot target variable Y=1 (YoY IPI decline) share over years and by top/bottom countries."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2), dpi=200)

    yr_df = class_df[(class_df["dimension"] == "year") & (class_df["group"] >= "2005")].copy()
    yr_df = yr_df.sort_values("group")
    colors = ["#C62828" if v >= 50.0 else "#1565C0" for v in yr_df["y1_share_pct"]]
    ax1.bar(yr_df["group"], yr_df["y1_share_pct"], color=colors, alpha=0.88)
    ax1.axhline(50.0, color="#455A64", linestyle="--", linewidth=1.0)
    ax1.set_ylim(0, 95)
    ax1.set_xticks(range(len(yr_df)))
    ax1.set_xticklabels(yr_df["group"], rotation=45, fontsize=8.2)
    ax1.set_ylabel("Odsetek obserwacji Y = 1 (spadek produkcji r/r, %)", fontsize=9.5)
    ax1.set_title("Udział spadków produkcji (Y = 1) według lat (od 2005 r.)", fontsize=11.5, fontweight="bold")
    ax1.grid(axis="y", alpha=0.3)
    for idx, (_, r) in enumerate(yr_df.iterrows()):
        ax1.text(idx, r["y1_share_pct"] + 1.5, f"{r['y1_share_pct']:.0f}%", ha="center", fontsize=7.0)

    ct_df = class_df[class_df["dimension"] == "country_2010_2026"].sort_values("y1_share_pct", ascending=True)
    ax2.barh(ct_df["group"], ct_df["y1_share_pct"], color="#2E7D32", alpha=0.85)
    ax2.axvline(50.0, color="#455A64", linestyle="--", linewidth=1.0)
    ax2.set_xlim(0, 75)
    ax2.set_xlabel("Odsetek obserwacji Y = 1 w oknie od 2010 r. (%)", fontsize=9.5)
    ax2.set_title("Udział spadków produkcji (Y = 1) według państw (aktywne w IPI)", fontsize=11.5, fontweight="bold")
    ax2.grid(axis="x", alpha=0.3)
    for idx, (_, r) in enumerate(ct_df.iterrows()):
        ax2.text(r["y1_share_pct"] + 0.8, idx, f"{r['y1_share_pct']:.1f}% (n={int(r['total_obs']):,})", va="center", fontsize=7.5)

    fig.suptitle("Rozkład zmiennej objaśnianej Y (spadek IPI r/r na bazie indeksu CA I21)", fontsize=13.5, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


# Main Audit Pipeline

def run_audit(download: bool = False, offline: bool = False) -> None:
    if download and not offline:
        download_all_sources(force=True)
    elif not offline:
        download_all_sources(force=False)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    MATRICES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/7] Loading Eurostat IPI, PPI (Total/Dom/NonDom), and Country BCS")
    ipi_times, ipi_ca_raw, ipi_ca_dups = load_eurostat_tsv(
        "sts_inpr_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "CA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    _, ipi_sca_raw, ipi_sca_dups = load_eurostat_tsv(
        "sts_inpr_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "SCA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    _, ipi_nsa_raw, _ = load_eurostat_tsv(
        "sts_inpr_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    _, ipi_pch_sm_raw, _ = load_eurostat_tsv(
        "sts_inpr_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "CA" and d["unit"] == "PCH_SM",
        lambda d: (d["geo"], d["nace_r2"]),
    )

    ppi_times, ppi_tot_raw, ppi_tot_dups = load_eurostat_tsv(
        "sts_inpp_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    _, ppi_dom_raw, ppi_dom_dups = load_eurostat_tsv(
        "sts_inppd_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )
    _, ppi_ndom_raw, ppi_ndom_dups = load_eurostat_tsv(
        "sts_inppnd_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] in NACE24_SET and d["indic_bt"] == "PRC_PRR_NDOM" and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: (d["geo"], d["nace_r2"]),
    )

    bcs_ctry_times, bcs_ctry_raw, bcs_ctry_dups = load_eurostat_tsv(
        "ei_bsin_m_r2",
        lambda d: d["geo"] in EU27_SET and d["s_adj"] == "SA" and d["indic"] in {"BS-ICI", "BS-IPE", "BS-IOB", "BS-IEOB", "BS-ISFP", "BS-IPT", "BS-ISPE", "BS-IEME-BAL"},
        lambda d: (d["indic"], d["geo"]),
    )

    print("[2/7] Loading DG ECFIN Subsector BCS (24 NACE Divisions, SA)")
    ecfin_months, ecfin_sa_raw, ecfin_dups = load_ecfin_subsectors(
        ECFIN_DIR / "industry_subsectors_sa_nace2.zip",
        "industry_subsectors_sa_m_nace2.xlsx",
        questions=("COF", "5", "2"),
    )

    ipi_max_ym = ipi_times[-1]
    ppi_max_ym = ppi_times[-1]
    bcs_ctry_max_ym = bcs_ctry_times[-1]
    ecfin_max_ym = ecfin_months[-1]

    print(f"Latest months -> IPI: {ipi_max_ym}, PPI: {ppi_max_ym}, Country BCS: {bcs_ctry_max_ym}, Sectoral BCS: {ecfin_max_ym}")

    win_ipi = month_range("2010-01", ipi_max_ym)
    win_ppi = month_range("2010-01", ppi_max_ym)
    win_bcs = month_range("2010-01", ecfin_max_ym)

    # Clean numeric maps for modeling & lag calculations
    ipi_ca_num = extract_numeric(ipi_ca_raw)
    ipi_sca_num = extract_numeric(ipi_sca_raw)
    ipi_nsa_num = extract_numeric(ipi_nsa_raw)
    ipi_pch_sm_num = extract_numeric(ipi_pch_sm_raw)
    ppi_tot_num = extract_numeric(ppi_tot_raw)
    bcs_sec_cof_num = extract_numeric(ecfin_sa_raw["COF"])
    bcs_sec_q5_num = extract_numeric(ecfin_sa_raw["5"])
    bcs_sec_q2_num = extract_numeric(ecfin_sa_raw["2"])
    bcs_ctry_ici_num = {g: {ym: v for ym, (v, _) in bcs_ctry_raw.get(("BS-ICI", g), {}).items() if v is not None} for g in EU27_CODES}
    bcs_ctry_ipe_num = {g: {ym: v for ym, (v, _) in bcs_ctry_raw.get(("BS-IPE", g), {}).items() if v is not None} for g in EU27_CODES}
    bcs_ctry_iob_num = {g: {ym: v for ym, (v, _) in bcs_ctry_raw.get(("BS-IOB", g), {}).items() if v is not None} for g in EU27_CODES}

    # [3/7] Detailed Data Availability Table (reports/data_availability.csv)
    print("[3/7] Computing detailed 648-cell availability and quality flags")
    avail_rows: list[dict[str, Any]] = []

    sources_648 = [
        ("sts_inpr_m", "IPI_SCA_I21", "country-sector", ipi_sca_raw, win_ipi, ipi_sca_dups),
        ("sts_inpr_m", "IPI_CA_I21", "country-sector", ipi_ca_raw, win_ipi, ipi_ca_dups),
        ("sts_inpp_m", "PPI_TOTAL_NSA_I21", "country-sector", ppi_tot_raw, win_ppi, ppi_tot_dups),
        ("sts_inppd_m", "PPI_DOM_NSA_I21", "country-sector", ppi_dom_raw, win_ppi, ppi_dom_dups),
        ("sts_inppnd_m", "PPI_NDOM_NSA_I21", "country-sector", ppi_ndom_raw, win_ppi, ppi_ndom_dups),
        ("ecfin_subsectors_sa", "ICI_COF_SA", "country-sector", ecfin_sa_raw["COF"], win_bcs, ecfin_dups),
        ("ecfin_subsectors_sa", "PROD_EXP_Q5_SA", "country-sector", ecfin_sa_raw["5"], win_bcs, 0),
        ("ecfin_subsectors_sa", "ORDER_BOOKS_Q2_SA", "country-sector", ecfin_sa_raw["2"], win_bcs, 0),
    ]

    for ds_name, ind_name, gran, raw_dict, win, dups in sources_648:
        for geo in EU27_CODES:
            for sec in NACE24_CODES:
                note = ECFIN_METHODOLOGICAL_NOTES.get(geo, "") if ds_name.startswith("ecfin") else ""
                row = compute_series_metrics(
                    raw_dict.get((geo, sec)),
                    win,
                    ds_name,
                    ind_name,
                    gran,
                    geo,
                    sec,
                    duplicate_obs=0 if dups == 0 else dups,
                    extra_notes=note,
                )
                avail_rows.append(row)

    # Country-level Eurostat BCS rows
    for indic in ["BS-ICI", "BS-IPE", "BS-IOB", "BS-IEOB", "BS-ISFP", "BS-IPT", "BS-ISPE", "BS-IEME-BAL"]:
        for geo in EU27_CODES:
            note = ECFIN_METHODOLOGICAL_NOTES.get(geo, "")
            row = compute_series_metrics(
                bcs_ctry_raw.get((indic, geo)),
                win_bcs,
                "ei_bsin_m_r2",
                f"{indic}_SA",
                "country",
                geo,
                "C_TOTAL_COUNTRY",
                duplicate_obs=bcs_ctry_dups,
                extra_notes=note,
            )
            avail_rows.append(row)

    avail_df = pd.DataFrame(avail_rows)
    avail_df.to_csv(REPORTS_DIR / "data_availability.csv", index=False, encoding="utf-8-sig")

    # [4/7] Model Eligibility, Matrices (reports/matrices/), Sample Sizes
    print("[4/7] Evaluating calendar-lag Model A/B samples and matrices")
    # Evaluate all 648 x months from 2000-01 to ipi_max_ym for BOTH nowcast and forecast
    all_eval_months = month_range("2000-01", ipi_max_ym)

    # Accumulate per-period, per-country-sector (2010-2026), waterfall, and class dist
    mat_counts = {
        "model_a": defaultdict(int),
        "model_b_sec": defaultdict(int),
        "model_b_ctry": defaultdict(int),
        "common": defaultdict(int),
        "model_a_fcst": defaultdict(int),
        "model_b_sec_fcst": defaultdict(int),
    }

    # Waterfall counters (2010-01..ipi_max_ym)
    wf_now = Counter()
    wf_fcst = Counter()
    wf_now_2005 = Counter()
    split_counts = defaultdict(lambda: Counter())  # split -> model -> count

    # Class distribution counters
    y_by_year = defaultdict(Counter)
    y_by_country_2010 = defaultdict(Counter)
    y_by_sector_2010 = defaultdict(Counter)
    y_overall_2010 = Counter()
    y_common_2010 = Counter()
    y_common_by_year = defaultdict(Counter)

    # Period comparison accumulators
    period_stats = {p_label: Counter() for p_label, _ in PERIOD_STARTS}
    period_active_pairs = {p_label: defaultdict(set) for p_label, _ in PERIOD_STARTS}

    # Precompute country-sector eligibility across 2000-01..ipi_max_ym
    for geo in EU27_CODES:
        for sec in NACE24_CODES:
            key = (geo, sec)
            for ym in all_eval_months:
                ev_now = evaluate_model_observation(
                    geo, sec, ym,
                    ipi_ca_num, ipi_sca_num, ppi_tot_num,
                    bcs_sec_cof_num, bcs_sec_q5_num, bcs_sec_q2_num,
                    bcs_ctry_ici_num, bcs_ctry_ipe_num, bcs_ctry_iob_num,
                    horizon="nowcast",
                )
                ev_fcst = evaluate_model_observation(
                    geo, sec, ym,
                    ipi_ca_num, ipi_sca_num, ppi_tot_num,
                    bcs_sec_cof_num, bcs_sec_q5_num, bcs_sec_q2_num,
                    bcs_ctry_ici_num, bcs_ctry_ipe_num, bcs_ctry_iob_num,
                    horizon="forecast",
                )

                yr = ym[:4]
                if ev_now["has_target"]:
                    y_by_year[yr][ev_now["y"]] += 1

                # 2005-2026 stats
                if ym >= "2005-01":
                    wf_now_2005["theoretical"] += 1
                    for k_ev in ("has_raw_ipi", "has_target", "model_a", "model_b_core_sec", "model_b_full_sec", "model_b_core_ctry", "model_b_full_ctry"):
                        if ev_now[k_ev]:
                            wf_now_2005[k_ev] += 1

                # 2010-2026 baseline stats
                if ym >= "2010-01":
                    wf_now["theoretical"] += 1
                    wf_fcst["theoretical"] += 1
                    for k_ev in ("has_raw_ipi", "has_target", "model_a", "model_b_core_sec", "model_b_full_sec", "model_b_core_ctry", "model_b_full_ctry"):
                        if ev_now[k_ev]:
                            wf_now[k_ev] += 1
                        if ev_fcst[k_ev]:
                            wf_fcst[k_ev] += 1

                    if ev_now["model_a"]:
                        mat_counts["model_a"][key] += 1
                    if ev_now["model_b_full_sec"]:
                        mat_counts["model_b_sec"][key] += 1
                        mat_counts["common"][key] += 1
                    if ev_now["model_b_full_ctry"]:
                        mat_counts["model_b_ctry"][key] += 1
                    if ev_fcst["model_a"]:
                        mat_counts["model_a_fcst"][key] += 1
                    if ev_fcst["model_b_full_sec"]:
                        mat_counts["model_b_sec_fcst"][key] += 1

                    if ev_now["has_target"]:
                        yv = ev_now["y"]
                        y_overall_2010[yv] += 1
                        y_by_country_2010[geo][yv] += 1
                        y_by_sector_2010[sec][yv] += 1
                    if ev_now["model_b_full_sec"]:
                        y_common_2010[ev_now["y"]] += 1
                        y_common_by_year[yr][ev_now["y"]] += 1

                    # Chronological split tracking (2010-2022 / 2023-2024 / 2025+)
                    if ym <= "2022-12":
                        sp = "train_2010_2022"
                    elif ym <= "2024-12":
                        sp = "val_2023_2024"
                    else:
                        sp = "test_2025_plus"
                    for mk in ("model_a", "model_b_core_sec", "model_b_full_sec", "model_b_full_ctry"):
                        if ev_now[mk]:
                            split_counts[sp][f"nowcast_{mk}"] += 1
                        if ev_fcst[mk]:
                            split_counts[sp][f"forecast_{mk}"] += 1

                # Also track 2005-2022 extended train split
                if "2005-01" <= ym <= "2022-12":
                    for mk in ("model_a", "model_b_core_sec", "model_b_full_sec", "model_b_full_ctry"):
                        if ev_now[mk]:
                            split_counts["train_2005_2022"][f"nowcast_{mk}"] += 1
                        if ev_fcst[mk]:
                            split_counts["train_2005_2022"][f"forecast_{mk}"] += 1

                # Period comparisons
                has_ppi_raw = ym in ppi_tot_num.get(key, {})
                has_ici_sec = ym in bcs_sec_cof_num.get(key, {})
                has_ici_ctry = ym in bcs_ctry_ici_num.get(geo, {})
                for p_label, p_start in PERIOD_STARTS:
                    if ym >= p_start:
                        ps = period_stats[p_label]
                        pa = period_active_pairs[p_label]
                        ps["total_cells"] += 1
                        if ev_now["has_raw_ipi"]:
                            ps["ipi_obs"] += 1
                            pa["ipi"].add(key)
                        if has_ppi_raw:
                            ps["ppi_obs"] += 1
                            pa["ppi"].add(key)
                        if has_ici_sec:
                            ps["ici_sec_obs"] += 1
                            pa["ici_sec"].add(key)
                        if has_ici_ctry:
                            ps["ici_ctry_obs"] += 1
                        if ev_now["model_a"]:
                            ps["model_a_now"] += 1
                            pa["model_a"].add(key)
                        if ev_now["model_b_core_sec"]:
                            ps["model_b_core_sec_now"] += 1
                        if ev_now["model_b_full_sec"]:
                            ps["model_b_full_sec_now"] += 1
                            pa["common"].add(key)
                        if ev_now["model_b_full_ctry"]:
                            ps["model_b_full_ctry_now"] += 1
                            pa["model_b_ctry"].add(key)
                        if ev_fcst["model_a"]:
                            ps["model_a_fcst"] += 1
                        if ev_fcst["model_b_full_sec"]:
                            ps["model_b_full_sec_fcst"] += 1

    # Helper to build 27x24 matrix from data_availability.csv
    def pivot_avail(indicator_code: str) -> pd.DataFrame:
        sub = avail_df[avail_df["indicator"] == indicator_code]
        mat = sub.pivot(index="country", columns="sector", values="completeness_pct")
        return mat.reindex(index=EU27_CODES, columns=NACE24_CODES).fillna(0.0).round(2)

    def count_dict_to_matrix(cnt_dict: dict[tuple[str, str], int], denom: int) -> pd.DataFrame:
        mat = pd.DataFrame(0.0, index=EU27_CODES, columns=NACE24_CODES)
        for g in EU27_CODES:
            for s in NACE24_CODES:
                mat.loc[g, s] = round(100.0 * cnt_dict.get((g, s), 0) / denom, 2)
        mat.index.name = "country"
        return mat

    n_win_ipi = len(win_ipi)
    mat_ipi = pivot_avail("IPI_SCA_I21")
    mat_ppi = pivot_avail("PPI_TOTAL_NSA_I21")
    mat_ici = pivot_avail("ICI_COF_SA")
    mat_pe = pivot_avail("PROD_EXP_Q5_SA")
    mat_ob = pivot_avail("ORDER_BOOKS_Q2_SA")
    mat_model_a = count_dict_to_matrix(mat_counts["model_a"], n_win_ipi)
    mat_model_b = count_dict_to_matrix(mat_counts["model_b_sec"], n_win_ipi)
    mat_model_b_ctry = count_dict_to_matrix(mat_counts["model_b_ctry"], n_win_ipi)
    mat_common = count_dict_to_matrix(mat_counts["common"], n_win_ipi)

    # Save all required matrices
    mat_ipi.to_csv(MATRICES_DIR / "ipi_availability.csv", encoding="utf-8-sig")
    mat_ppi.to_csv(MATRICES_DIR / "ppi_availability.csv", encoding="utf-8-sig")
    mat_ici.to_csv(MATRICES_DIR / "ici_availability.csv", encoding="utf-8-sig")
    mat_pe.to_csv(MATRICES_DIR / "production_expectations_availability.csv", encoding="utf-8-sig")
    mat_ob.to_csv(MATRICES_DIR / "order_books_availability.csv", encoding="utf-8-sig")
    mat_model_a.to_csv(MATRICES_DIR / "model_a_availability.csv", encoding="utf-8-sig")
    mat_model_b.to_csv(MATRICES_DIR / "model_b_availability.csv", encoding="utf-8-sig")
    mat_model_b_ctry.to_csv(MATRICES_DIR / "model_b_country_bcs_availability.csv", encoding="utf-8-sig")
    mat_common.to_csv(MATRICES_DIR / "common_sample_availability.csv", encoding="utf-8-sig")

    # Separate country-level BCS table (ei_bsin_m_r2)
    ctry_bcs_sub = avail_df[avail_df["dataset"] == "ei_bsin_m_r2"]
    mat_ctry_bcs = ctry_bcs_sub.pivot(index="country", columns="indicator", values="completeness_pct").reindex(index=EU27_CODES).round(2)
    mat_ctry_bcs.to_csv(MATRICES_DIR / "country_bcs_availability.csv", encoding="utf-8-sig")

    # [5/7] Rankings, Period Comparison, Panel Variants, Publication Lags, Class Dist
    print("[5/7] Exporting rankings, period comparison, sample sizes, lags, class dist")

    # 5a. Sector Ranking (all 24 NACE divisions)
    sector_rows = []
    for sec in NACE24_CODES:
        ipi_s = avail_df[(avail_df["indicator"] == "IPI_SCA_I21") & (avail_df["sector"] == sec)]
        ppi_s = avail_df[(avail_df["indicator"] == "PPI_TOTAL_NSA_I21") & (avail_df["sector"] == sec)]
        ici_s = avail_df[(avail_df["indicator"] == "ICI_COF_SA") & (avail_df["sector"] == sec)]
        pe_s = avail_df[(avail_df["indicator"] == "PROD_EXP_Q5_SA") & (avail_df["sector"] == sec)]
        ob_s = avail_df[(avail_df["indicator"] == "ORDER_BOOKS_Q2_SA") & (avail_df["sector"] == sec)]

        ma_obs = sum(mat_counts["model_a"][(g, sec)] for g in EU27_CODES)
        mb_sec_obs = sum(mat_counts["model_b_sec"][(g, sec)] for g in EU27_CODES)
        mb_ctry_obs = sum(mat_counts["model_b_ctry"][(g, sec)] for g in EU27_CODES)
        ma_ctries = sum(1 for g in EU27_CODES if mat_counts["model_a"][(g, sec)] > 0)
        mb_sec_ctries = sum(1 for g in EU27_CODES if mat_counts["model_b_sec"][(g, sec)] > 0)
        mb_ctry_ctries = sum(1 for g in EU27_CODES if mat_counts["model_b_ctry"][(g, sec)] > 0)

        active_ipi_lengths = ipi_s[ipi_s["available_obs"] > 0]["available_obs"]
        latest_ipi_cnt = int((ipi_s["last_month_in_window"] == ipi_max_ym).sum())

        sector_rows.append({
            "sector": sec,
            "sector_name_pl": NACE24_METADATA[sec]["name_pl"],
            "sector_name_en": NACE24_METADATA[sec]["name_en"],
            "ipi_completeness_pct": round(float(ipi_s["completeness_pct"].mean()), 2),
            "ipi_active_countries": int((ipi_s["available_obs"] > 0).sum()),
            "ipi_completeness_among_20_reporting_pct": round(100.0 * float(ipi_s["available_obs"].sum()) / (20 * n_win_ipi), 2),
            "ipi_mean_months_active": round(float(active_ipi_lengths.mean()), 1) if len(active_ipi_lengths) else 0.0,
            "ipi_countries_at_latest_month": latest_ipi_cnt,
            "ipi_confidential_obs": int(ipi_s["confidential_obs"].sum()),
            "ppi_completeness_pct": round(float(ppi_s["completeness_pct"].mean()), 2),
            "ppi_active_countries": int((ppi_s["available_obs"] > 0).sum()),
            "ici_sectoral_completeness_pct": round(float(ici_s["completeness_pct"].mean()), 2),
            "ici_sectoral_active_countries": int((ici_s["available_obs"] > 0).sum()),
            "prod_exp_completeness_pct": round(float(pe_s["completeness_pct"].mean()), 2),
            "order_books_completeness_pct": round(float(ob_s["completeness_pct"].mean()), 2),
            "model_a_usable_obs": ma_obs,
            "model_a_active_countries": ma_ctries,
            "model_a_completeness_pct": round(100.0 * ma_obs / (27 * n_win_ipi), 2),
            "model_b_sectoral_usable_obs": mb_sec_obs,
            "model_b_sectoral_active_countries": mb_sec_ctries,
            "common_sample_completeness_pct": round(100.0 * mb_sec_obs / (27 * n_win_ipi), 2),
            "common_sample_active_countries": mb_sec_ctries,
            "model_b_country_bcs_usable_obs": mb_ctry_obs,
            "model_b_country_bcs_active_countries": mb_ctry_ctries,
            "usable_in_model_a": ma_obs > 0,
            "usable_in_model_b": mb_sec_obs > 0,
        })

    sector_df = pd.DataFrame(sector_rows).sort_values(
        ["common_sample_completeness_pct", "ipi_completeness_pct", "ppi_completeness_pct"],
        ascending=False,
    ).reset_index(drop=True)
    sector_df.insert(0, "rank", np.arange(1, len(sector_df) + 1))
    sector_df.to_csv(REPORTS_DIR / "sector_ranking.csv", index=False, encoding="utf-8-sig")

    # 5b. Country Ranking (all 27 EU countries)
    # Check Section C aggregate availability in sts_inpr_m and sts_inpp_m
    _, ipi_sec_c, _ = load_eurostat_tsv(
        "sts_inpr_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] == "C" and d["s_adj"] == "SCA" and d["unit"] == "I21",
        lambda d: d["geo"],
    )
    _, ppi_sec_c, _ = load_eurostat_tsv(
        "sts_inpp_m",
        lambda d: d["geo"] in EU27_SET and d["nace_r2"] == "C" and d["s_adj"] == "NSA" and d["unit"] == "I21",
        lambda d: d["geo"],
    )

    country_rows = []
    for geo in EU27_CODES:
        ipi_g = avail_df[(avail_df["indicator"] == "IPI_SCA_I21") & (avail_df["country"] == geo)]
        ppi_g = avail_df[(avail_df["indicator"] == "PPI_TOTAL_NSA_I21") & (avail_df["country"] == geo)]
        ici_g = avail_df[(avail_df["indicator"] == "ICI_COF_SA") & (avail_df["country"] == geo)]
        ctry_ici_g = avail_df[(avail_df["indicator"] == "BS-ICI_SA") & (avail_df["country"] == geo)].iloc[0]

        ma_obs = sum(mat_counts["model_a"][(geo, s)] for s in NACE24_CODES)
        mb_sec_obs = sum(mat_counts["model_b_sec"][(geo, s)] for s in NACE24_CODES)
        mb_ctry_obs = sum(mat_counts["model_b_ctry"][(geo, s)] for s in NACE24_CODES)

        ipi_last = sorted([m for m in ipi_g["last_month_in_window"] if m])[-1] if (ipi_g["last_month_in_window"] != "").any() else ""
        ppi_last = sorted([m for m in ppi_g["last_month_in_window"] if m])[-1] if (ppi_g["last_month_in_window"] != "").any() else ""
        ici_last = sorted([m for m in ici_g["last_month_in_window"] if m])[-1] if (ici_g["last_month_in_window"] != "").any() else ""

        sec_c_ipi_obs = sum(1 for ym in win_ipi if ipi_sec_c.get(geo, {}).get(ym, (None, ""))[0] is not None)
        sec_c_ppi_obs = sum(1 for ym in win_ppi if ppi_sec_c.get(geo, {}).get(ym, (None, ""))[0] is not None)

        ipi_active_s = int((ipi_g["available_obs"] > 0).sum())
        ppi_active_s = int((ppi_g["available_obs"] > 0).sum())
        ebs_note = "Wyłączenie małych państw EBS (brak działów 2-cyfr. IPI)" if ipi_active_s == 0 else (
            "Brak działów 2-cyfr. PPI (EBS)" if ppi_active_s == 0 else (
                "Wysoka poufność @C w IPI (tylko 6/24 działów)" if geo == "IE" else "Pełne/częściowe raportowanie 2-cyfr."
            )
        )

        country_rows.append({
            "country": geo,
            "iso2_code": EU27_METADATA[geo]["iso2"],
            "country_name_pl": EU27_METADATA[geo]["name_pl"],
            "country_name_en": EU27_METADATA[geo]["name_en"],
            "ipi_completeness_pct": round(float(ipi_g["completeness_pct"].mean()), 2),
            "ipi_active_sectors": ipi_active_s,
            "ipi_confidential_sectors": int((ipi_g["confidential_obs"] > 0).sum()),
            "ipi_latest_month": ipi_last,
            "ipi_section_c_completeness_pct": round(100.0 * sec_c_ipi_obs / n_win_ipi, 2),
            "ppi_completeness_pct": round(float(ppi_g["completeness_pct"].mean()), 2),
            "ppi_active_sectors": ppi_active_s,
            "ppi_latest_month": ppi_last,
            "ppi_section_c_completeness_pct": round(100.0 * sec_c_ppi_obs / len(win_ppi), 2),
            "ici_sectoral_completeness_pct": round(float(ici_g["completeness_pct"].mean()), 2),
            "ici_sectoral_active_sectors": int((ici_g["available_obs"] > 0).sum()),
            "ici_sectoral_latest_month": ici_last,
            "ici_country_completeness_pct": float(ctry_ici_g["completeness_pct"]),
            "ici_country_latest_month": ctry_ici_g["last_month_in_window"],
            "model_a_usable_obs": ma_obs,
            "model_a_completeness_pct": round(100.0 * ma_obs / (24 * n_win_ipi), 2),
            "model_b_sectoral_usable_obs": mb_sec_obs,
            "common_sample_completeness_pct": round(100.0 * mb_sec_obs / (24 * n_win_ipi), 2),
            "common_sample_active_sectors": sum(1 for s in NACE24_CODES if mat_counts["common"][(geo, s)] > 0),
            "model_b_country_bcs_usable_obs": mb_ctry_obs,
            "reporting_status_note": ebs_note,
        })

    country_df = pd.DataFrame(country_rows).sort_values(
        ["common_sample_completeness_pct", "ipi_completeness_pct", "ppi_completeness_pct"],
        ascending=False,
    ).reset_index(drop=True)
    country_df.insert(0, "rank", np.arange(1, len(country_df) + 1))
    country_df.to_csv(REPORTS_DIR / "country_ranking.csv", index=False, encoding="utf-8-sig")

    # 5c. Period Comparison (2000-2026 .. 2020-2026)
    period_rows = []
    for p_label, p_start in PERIOD_STARTS:
        ps = period_stats[p_label]
        pa = period_active_pairs[p_label]
        n_m = len(month_range(p_start, ipi_max_ym))
        denom = 648 * n_m
        period_rows.append({
            "period": p_label,
            "start_month": p_start,
            "end_month_ipi": ipi_max_ym,
            "calendar_months": n_m,
            "theoretical_obs_648": denom,
            "ipi_raw_obs": ps["ipi_obs"],
            "ipi_completeness_pct": round(100.0 * ps["ipi_obs"] / denom, 2),
            "ipi_active_pairs": len(pa["ipi"]),
            "ppi_raw_obs": ps["ppi_obs"],
            "ppi_completeness_pct": round(100.0 * ps["ppi_obs"] / denom, 2),
            "ppi_active_pairs": len(pa["ppi"]),
            "ici_sectoral_obs": ps["ici_sec_obs"],
            "ici_sectoral_completeness_pct": round(100.0 * ps["ici_sec_obs"] / denom, 2),
            "ici_sectoral_active_pairs": len(pa["ici_sec"]),
            "ici_country_obs_expanded_648": ps["ici_ctry_obs"],
            "ici_country_completeness_pct": round(100.0 * ps["ici_ctry_obs"] / denom, 2),
            "model_a_nowcast_obs": ps["model_a_now"],
            "model_a_active_pairs": len(pa["model_a"]),
            "model_b_core_sec_nowcast_obs": ps["model_b_core_sec_now"],
            "model_b_full_sec_nowcast_obs": ps["model_b_full_sec_now"],
            "model_b_full_ctry_nowcast_obs": ps["model_b_full_ctry_now"],
            "model_a_forecast_obs": ps["model_a_fcst"],
            "model_b_full_sec_forecast_obs": ps["model_b_full_sec_fcst"],
            "common_sample_completeness_pct": round(100.0 * ps["model_b_full_sec_now"] / denom, 2),
            "common_sample_active_pairs": len(pa["common"]),
            "common_sample_active_countries": len({g for g, _ in pa["common"]}),
            "common_sample_active_sectors": len({s for _, s in pa["common"]}),
        })
    period_df = pd.DataFrame(period_rows)
    period_df.to_csv(REPORTS_DIR / "period_comparison.csv", index=False, encoding="utf-8-sig")

    # 5d. Model Sample Sizes & Panel Variants (Section 8.5 & 8.7)
    # Variant 1: All available combinations across 27 countries x 24 sectors (unbalanced)
    # Variant 2: High-completeness sectors only (>= 75% IPI among the 20 reporting states, i.e. excludes C12, C19, C21, C30 etc.)
    high_comp_sectors = set(sector_df[sector_df["ipi_completeness_among_20_reporting_pct"] >= 80.0]["sector"])
    v2_common = sum(v for (g, s), v in mat_counts["common"].items() if s in high_comp_sectors)
    v2_pairs_common = sum(1 for (g, s), v in mat_counts["common"].items() if s in high_comp_sectors and v > 0)

    # Variant 3: Strict quality filter: only country-sector series with >= 80% completeness in common sample (2010-2026)
    v3_pairs = {k for k, v in mat_counts["common"].items() if (100.0 * v / n_win_ipi) >= 80.0}
    v3_common = sum(mat_counts["common"][k] for k in v3_pairs)
    v3_ctries = len({g for g, _ in v3_pairs})
    v3_secs = len({s for _, s in v3_pairs})

    # Variant 3b: >= 90% completeness in common sample (2010-2026)
    v3b_pairs = {k for k, v in mat_counts["common"].items() if (100.0 * v / n_win_ipi) >= 90.0}
    v3b_common = sum(mat_counts["common"][k] for k in v3b_pairs)

    p_base = f"2010-01..{ipi_max_ym}"
    p_ext = f"2005-01..{ipi_max_ym}"
    p_test = f"2025-01..{ipi_max_ym}"
    sample_rows = [
        {"stage_or_variant": "0_theoretical_panel_2010_2026", "horizon": "baseline", "period": p_base, "countries": 27, "sectors": 24, "active_pairs": 648, "observations": wf_now["theoretical"], "pct_of_theoretical": 100.0, "description": f"Teoretyczny panel 27 państw x 24 działy NACE x {n_win_ipi} mies."},
        {"stage_or_variant": "1_raw_ipi_ca_i21", "horizon": "baseline", "period": p_base, "countries": 20, "sectors": 24, "active_pairs": len([k for k, v in ipi_ca_num.items() if any(m >= "2010-01" for m in v)]), "observations": wf_now["has_raw_ipi"], "pct_of_theoretical": round(100.0 * wf_now["has_raw_ipi"] / wf_now["theoretical"], 2), "description": "Surowe obserwacje IPI (sts_inpr_m, CA, I21)"},
        {"stage_or_variant": "2_target_y_constructible", "horizon": "baseline", "period": p_base, "countries": 20, "sectors": 24, "active_pairs": len([k for k in ipi_ca_num if any(m >= "2010-01" and shift_ym(m, -12) in ipi_ca_num[k] for m in ipi_ca_num[k])]), "observations": wf_now["has_target"], "pct_of_theoretical": round(100.0 * wf_now["has_target"] / wf_now["theoretical"], 2), "description": "Obserwacje ze skonstruowaną zmienną Y (wymagane IPI_t i IPI_{t-12})"},
        {"stage_or_variant": "3_model_a_nowcast", "horizon": "nowcast_h0", "period": p_base, "countries": len({g for (g, _), v in mat_counts["model_a"].items() if v > 0}), "sectors": len({s for (_, s), v in mat_counts["model_a"].items() if v > 0}), "active_pairs": sum(1 for v in mat_counts["model_a"].values() if v > 0), "observations": wf_now["model_a"], "pct_of_theoretical": round(100.0 * wf_now["model_a"] / wf_now["theoretical"], 2), "description": "Model A (wyłącznie IPI, pełny zestaw opóźnień i zmienności, h=0)"},
        {"stage_or_variant": "4_model_b_core_sectoral_bcs_nowcast", "horizon": "nowcast_h0", "period": p_base, "countries": 19, "sectors": 24, "active_pairs": sum(1 for g in EU27_CODES for s in NACE24_CODES if mat_counts["common"][(g, s)] > 0), "observations": wf_now["model_b_core_sec"], "pct_of_theoretical": round(100.0 * wf_now["model_b_core_sec"] / wf_now["theoretical"], 2), "description": "Model B podstawowy (Model A + ppi_yoy + podsektorowe ICI DG ECFIN, h=0)"},
        {"stage_or_variant": "5_model_b_full_sectoral_bcs_nowcast_COMMON", "horizon": "nowcast_h0", "period": p_base, "countries": len({g for (g, _), v in mat_counts["common"].items() if v > 0}), "sectors": len({s for (_, s), v in mat_counts["common"].items() if v > 0}), "active_pairs": sum(1 for v in mat_counts["common"].values() if v > 0), "observations": wf_now["model_b_full_sec"], "pct_of_theoretical": round(100.0 * wf_now["model_b_full_sec"] / wf_now["theoretical"], 2), "description": "Model B pełny (BCS podsektorowy DG ECFIN) = wspólny zbiór porównawczy h=0"},
        {"stage_or_variant": "6_model_b_full_country_bcs_nowcast", "horizon": "nowcast_h0", "period": p_base, "countries": len({g for (g, _), v in mat_counts["model_b_ctry"].items() if v > 0}), "sectors": len({s for (_, s), v in mat_counts["model_b_ctry"].items() if v > 0}), "active_pairs": sum(1 for v in mat_counts["model_b_ctry"].values() if v > 0), "observations": wf_now["model_b_full_ctry"], "pct_of_theoretical": round(100.0 * wf_now["model_b_full_ctry"] / wf_now["theoretical"], 2), "description": "Model B pełny z krajowym BCS (Eurostat ei_bsin_m_r2 jako zmienna makroekonomiczna, h=0)"},
        {"stage_or_variant": "7_model_a_forecast_strict", "horizon": "forecast_h1", "period": p_base, "countries": len({g for (g, _), v in mat_counts["model_a_fcst"].items() if v > 0}), "sectors": len({s for (_, s), v in mat_counts["model_a_fcst"].items() if v > 0}), "active_pairs": sum(1 for v in mat_counts["model_a_fcst"].values() if v > 0), "observations": wf_fcst["model_a"], "pct_of_theoretical": round(100.0 * wf_fcst["model_a"] / wf_now["theoretical"], 2), "description": "Model A w trybie Forecasting (h=1, opóźnienie IPI od t-2)"},
        {"stage_or_variant": "8_model_b_full_sectoral_forecast_strict", "horizon": "forecast_h1", "period": p_base, "countries": len({g for (g, _), v in mat_counts["model_b_sec_fcst"].items() if v > 0}), "sectors": len({s for (_, s), v in mat_counts["model_b_sec_fcst"].items() if v > 0}), "active_pairs": sum(1 for v in mat_counts["model_b_sec_fcst"].values() if v > 0), "observations": wf_fcst["model_b_full_sec"], "pct_of_theoretical": round(100.0 * wf_fcst["model_b_full_sec"] / wf_now["theoretical"], 2), "description": "Model B pełny w trybie Forecasting (h=1, IPI/PPI t-2, BCS t-1)"},
        {"stage_or_variant": "9_extended_2005_2026_model_b_full_sectoral", "horizon": "nowcast_h0", "period": p_ext, "countries": 19, "sectors": 24, "active_pairs": len(period_active_pairs["2005-2026"]["common"]), "observations": wf_now_2005["model_b_full_sec"], "pct_of_theoretical": round(100.0 * wf_now_2005["model_b_full_sec"] / wf_now_2005["theoretical"], 2), "description": "Rozszerzony zakres od 2005 r. (obejmuje kryzys 2008-2009), Model B pełny (BCS podsektorowy)"},
        {"stage_or_variant": "9b_extended_2005_2026_model_b_full_country", "horizon": "nowcast_h0", "period": p_ext, "countries": 19, "sectors": 24, "active_pairs": len(period_active_pairs["2005-2026"]["model_b_ctry"]), "observations": wf_now_2005["model_b_full_ctry"], "pct_of_theoretical": round(100.0 * wf_now_2005["model_b_full_ctry"] / wf_now_2005["theoretical"], 2), "description": "Rozszerzony zakres od 2005 r., Model B pełny (BCS krajowy ei_bsin_m_r2)"},
        {"stage_or_variant": "variant_1_unbalanced_all_available", "horizon": "nowcast_h0", "period": p_base, "countries": len({g for (g, _), v in mat_counts["common"].items() if v > 0}), "sectors": 24, "active_pairs": sum(1 for v in mat_counts["common"].values() if v > 0), "observations": wf_now["model_b_full_sec"], "pct_of_theoretical": round(100.0 * wf_now["model_b_full_sec"] / wf_now["theoretical"], 2), "description": "Wariant 1: niezbilansowany panel obejmujący wszystkie dostępne kombinacje"},
        {"stage_or_variant": "variant_2_high_completeness_sectors_ge80", "horizon": "nowcast_h0", "period": p_base, "countries": 19, "sectors": len(high_comp_sectors), "active_pairs": v2_pairs_common, "observations": v2_common, "pct_of_theoretical": round(100.0 * v2_common / wf_now["theoretical"], 2), "description": f"Wariant 2: działy o kompletności IPI >=80% wśród 20 raportujących państw ({len(high_comp_sectors)}/24 działów)"},
        {"stage_or_variant": "variant_3_quality_filtered_series_ge80", "horizon": "nowcast_h0", "period": p_base, "countries": v3_ctries, "sectors": v3_secs, "active_pairs": len(v3_pairs), "observations": v3_common, "pct_of_theoretical": round(100.0 * v3_common / wf_now["theoretical"], 2), "description": "Wariant 3: pary kraj-sektor spełniające próg >=80% kompletności we wspólnym zbiorze"},
        {"stage_or_variant": "variant_3b_quality_filtered_series_ge90", "horizon": "nowcast_h0", "period": p_base, "countries": len({g for g, _ in v3b_pairs}), "sectors": len({s for _, s in v3b_pairs}), "active_pairs": len(v3b_pairs), "observations": v3b_common, "pct_of_theoretical": round(100.0 * v3b_common / wf_now["theoretical"], 2), "description": "Wariant 3b: pary kraj-sektor o kompletności >=90% we wspólnym zbiorze"},
        {"stage_or_variant": "split_train_2010_2022_common_nowcast", "horizon": "nowcast_h0", "period": "2010-01..2022-12", "countries": 19, "sectors": 24, "active_pairs": sum(1 for v in mat_counts["common"].values() if v > 0), "observations": split_counts["train_2010_2022"]["nowcast_model_b_full_sec"], "pct_of_theoretical": round(100.0 * split_counts["train_2010_2022"]["nowcast_model_b_full_sec"] / max(1, wf_now["model_b_full_sec"]), 2), "description": "Zbiór treningowy 2010-2022 (% wspólnego zbioru)"},
        {"stage_or_variant": "split_val_2023_2024_common_nowcast", "horizon": "nowcast_h0", "period": "2023-01..2024-12", "countries": 19, "sectors": 24, "active_pairs": sum(1 for v in mat_counts["common"].values() if v > 0), "observations": split_counts["val_2023_2024"]["nowcast_model_b_full_sec"], "pct_of_theoretical": round(100.0 * split_counts["val_2023_2024"]["nowcast_model_b_full_sec"] / max(1, wf_now["model_b_full_sec"]), 2), "description": "Zbiór walidacyjny 2023-2024 (% wspólnego zbioru)"},
        {"stage_or_variant": "split_test_2025_plus_common_nowcast", "horizon": "nowcast_h0", "period": p_test, "countries": 19, "sectors": 24, "active_pairs": sum(1 for v in mat_counts["common"].values() if v > 0), "observations": split_counts["test_2025_plus"]["nowcast_model_b_full_sec"], "pct_of_theoretical": round(100.0 * split_counts["test_2025_plus"]["nowcast_model_b_full_sec"] / max(1, wf_now["model_b_full_sec"]), 2), "description": "Zbiór testowy od 2025 r. (% wspólnego zbioru)"},
        {"stage_or_variant": "split_train_2005_2022_common_nowcast", "horizon": "nowcast_h0", "period": "2005-01..2022-12", "countries": 19, "sectors": 24, "active_pairs": len(period_active_pairs["2005-2026"]["common"]), "observations": split_counts["train_2005_2022"]["nowcast_model_b_full_sec"], "pct_of_theoretical": round(100.0 * split_counts["train_2005_2022"]["nowcast_model_b_full_sec"] / max(1, wf_now_2005["model_b_full_sec"]), 2), "description": "Rozszerzony zbiór treningowy 2005-2022 (% wspólnego zbioru od 2005 r.)"},
    ]
    sample_df = pd.DataFrame(sample_rows)
    sample_df.to_csv(REPORTS_DIR / "model_sample_sizes.csv", index=False, encoding="utf-8-sig")

    # Publication lags table (dynamic reference date)
    audit_dt = date.today()
    audit_date_str = audit_dt.isoformat()

    def end_of_month_date(ym: str) -> date:
        y, m = int(ym[:4]), int(ym[5:7])
        if m == 12:
            return date(y, 12, 31)
        return date(y, m + 1, 1) - timedelta(days=1)

    lag_rows = []
    # Dataset-level summary rows
    meta_files = {
        "sts_inpr_m": json.loads((RAW_DIR / "sts_inpr_m_meta.json").read_text(encoding="utf-8")),
        "sts_inpp_m": json.loads((RAW_DIR / "sts_inpp_m_meta.json").read_text(encoding="utf-8")),
        "sts_inppd_m": json.loads((RAW_DIR / "sts_inppd_m_meta.json").read_text(encoding="utf-8")),
        "sts_inppnd_m": json.loads((RAW_DIR / "sts_inppnd_m_meta.json").read_text(encoding="utf-8")),
        "ei_bsin_m_r2": json.loads((RAW_DIR / "ei_bsin_m_r2_meta.json").read_text(encoding="utf-8")),
    }

    dataset_lag_specs = [
        ("sts_inpr_m", "IPI (Industrial Production Index)", "EU_SUMMARY", ipi_max_ym, meta_files["sts_inpr_m"]["updated"], "1 miesiąc + 10 dni kalendarzowych (EBS); agregaty UE ~T+45 dni", "T+40 do T+45 dni", "Dostępny ok. 15. dnia miesiąca t+2"),
        ("sts_inpp_m", "PPI Total (Producer Price Index)", "EU_SUMMARY", ppi_max_ym, meta_files["sts_inpp_m"]["updated"], "1 miesiąc (T+30 dni, EBS); agregaty UE ~T+33–35 dni", "T+30 do T+35 dni", "Większość państw t-1 w połowie miesiąca t+1; część (DK, HR, LT) już t"),
        ("sts_inppd_m", "PPI Domestic Market", "EU_SUMMARY", ppi_max_ym, meta_files["sts_inppd_m"]["updated"], "1 miesiąc (T+30 dni, EBS)", "T+30 do T+35 dni", "Analogicznie do sts_inpp_m"),
        ("sts_inppnd_m", "PPI Non-Domestic Market", "EU_SUMMARY", ppi_max_ym, meta_files["sts_inppnd_m"]["updated"], "1 miesiąc (T+30 dni, EBS)", "T+30 do T+35 dni", "Analogicznie do sts_inpp_m"),
        ("ei_bsin_m_r2", "BCS Krajowy (ICI, ProdExp, OrderBooks)", "EU_SUMMARY", bcs_ctry_max_ym, meta_files["ei_bsin_m_r2"]["updated"], "2 dni robocze przed końcem miesiąca referencyjnego (DG ECFIN)", "T-2 dni (ok. 0 dni)", "Najwcześniejszy wskaźnik (znany przed końcem miesiąca t)"),
        ("ecfin_subsectors_sa", "BCS Podsektorowy NACE C10-C33 (COF, Q5, Q2)", "EU_SUMMARY", ecfin_max_ym, f"{meta_files['ei_bsin_m_r2']['updated'][:10]} (wydanie {ecfin_max_ym})", "2 dni robocze przed końcem miesiąca referencyjnego (DG ECFIN)", "T-2 dni (ok. 0 dni)", "Publikowany równolegle z komunikatem prasowym BCS"),
    ]
    for ds, label, scope, max_ym, upd, legal, approx_lag, note in dataset_lag_specs:
        eom = end_of_month_date(max_ym)
        emp_days = (audit_dt - eom).days
        lag_rows.append({
            "dataset": ds,
            "indicator": label,
            "scope": scope,
            "audit_reference_date": audit_date_str,
            "last_dataset_update": upd,
            "latest_available_month": max_ym,
            "empirical_lag_days_from_month_end": emp_days,
            "legal_transmission_deadline": legal,
            "typical_publication_lag": approx_lag,
            "operational_implication": note,
        })

    # Per-country empirical latest month & lag for IPI, PPI, Sectoral ICI, Country ICI
    for _, cr in country_df.sort_values("country").iterrows():
        g = cr["country"]
        for ds, ind_lbl, col_ym in [
            ("sts_inpr_m", "IPI_2digit_I21", "ipi_latest_month"),
            ("sts_inpp_m", "PPI_2digit_I21", "ppi_latest_month"),
            ("ecfin_subsectors_sa", "ICI_sectoral_SA", "ici_sectoral_latest_month"),
            ("ei_bsin_m_r2", "ICI_country_SA", "ici_country_latest_month"),
        ]:
            lm = cr[col_ym]
            emp_days = (audit_dt - end_of_month_date(lm)).days if lm else None
            lag_rows.append({
                "dataset": ds,
                "indicator": ind_lbl,
                "scope": g,
                "audit_reference_date": audit_date_str,
                "last_dataset_update": meta_files[ds]["updated"] if ds in meta_files else meta_files["ei_bsin_m_r2"]["updated"][:10],
                "latest_available_month": lm if lm else "BRAK",
                "empirical_lag_days_from_month_end": emp_days if emp_days is not None else "",
                "legal_transmission_deadline": "EBS / DG ECFIN",
                "typical_publication_lag": "",
                "operational_implication": cr["reporting_status_note"] if not lm else ("Opóźnienie o 1 mies. wzgl. liderów UE" if (ds == "sts_inpr_m" and lm < ipi_max_ym) else ("Zawieszenie publikacji" if (ds.startswith("ecfin") or ds == "ei_bsin_m_r2") and lm < ecfin_max_ym else "Na bieżąco")),
            })

    lag_df = pd.DataFrame(lag_rows)
    lag_df.to_csv(REPORTS_DIR / "publication_lags.csv", index=False, encoding="utf-8-sig")

    # 5f. Class Distribution Table (Section 8.7)
    class_rows = []
    def add_cls(dim_name: str, grp_name: str, cnt: Counter) -> None:
        n0 = cnt.get(0, 0)
        n1 = cnt.get(1, 0)
        tot = n0 + n1
        if tot == 0:
            return
        class_rows.append({
            "dimension": dim_name,
            "group": grp_name,
            "y0_count": n0,
            "y1_count": n1,
            "total_obs": tot,
            "y0_share_pct": round(100.0 * n0 / tot, 2),
            "y1_share_pct": round(100.0 * n1 / tot, 2),
        })

    add_cls("overall", "all_ipi_target_2010_2026", y_overall_2010)
    add_cls("overall", "common_sample_2010_2026", y_common_2010)
    for g in EU27_CODES:
        add_cls("country_2010_2026", g, y_by_country_2010[g])
    for s in NACE24_CODES:
        add_cls("sector_2010_2026", s, y_by_sector_2010[s])
    for yr in sorted(y_by_year.keys()):
        add_cls("year", yr, y_by_year[yr])
    for yr in sorted(y_common_by_year.keys()):
        add_cls("year_common_sample", yr, y_common_by_year[yr])

    class_df = pd.DataFrame(class_rows)
    class_df.to_csv(REPORTS_DIR / "class_distribution.csv", index=False, encoding="utf-8-sig")

    # 5g. Extended NACE Audit (3-digit, 4-digit, Sections B/C/D/E36, MIGs, EU27_2020)
    ext_rows = []
    for ds, sadj, unit, win in [
        ("sts_inpr_m", "SCA", "I21", win_ipi),
        ("sts_inpp_m", "NSA", "I21", win_ppi),
    ]:
        win_set = set(win)
        cat_stats = defaultdict(lambda: {"obs": 0, "series": 0, "countries": set(), "codes": set()})
        eu27_agg_obs = 0
        with gzip.open(RAW_DIR / f"{ds}.tsv.gz", "rt", encoding="utf-8") as fh:
            hdr = fh.readline().rstrip("\n").split("\t")
            dims = hdr[0].split("\\")[0].split(",")
            times = [t.strip() for t in hdr[1:]]
            win_idx = [i for i, t in enumerate(times) if t in win_set]
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                d = dict(zip(dims, parts[0].split(",")))
                if d["s_adj"] != sadj or d["unit"] != unit:
                    continue
                valid = sum(1 for i in win_idx if parts[1 + i].strip() and not parts[1 + i].strip().startswith(":"))
                if valid == 0:
                    continue
                if d["geo"] == "EU27_2020" and d["nace_r2"] in NACE24_SET:
                    eu27_agg_obs += valid
                if d["geo"] not in EU27_SET:
                    continue
                nace = d["nace_r2"]
                if nace in {"B", "C", "D", "B-D", "E36", "MIG_ING", "MIG_CAG", "MIG_COG", "MIG_DCOG", "MIG_NDCOG", "MIG_NRG"}:
                    grp = f"AGG_{nace}"
                elif nace in NACE24_SET:
                    grp = "NACE_C_2digit_C10_C33"
                elif nace.startswith("C") and len(nace) == 4 and nace[1:].isdigit():
                    grp = "NACE_C_3digit"
                elif nace.startswith("C") and len(nace) == 5 and nace[1:].isdigit():
                    grp = "NACE_C_4digit"
                else:
                    continue
                cat_stats[grp]["obs"] += valid
                cat_stats[grp]["series"] += 1
                cat_stats[grp]["countries"].add(d["geo"])
                cat_stats[grp]["codes"].add(nace)

        for grp, st in sorted(cat_stats.items()):
            ext_rows.append({
                "dataset": ds,
                "s_adj": sadj,
                "unit": unit,
                "category": grp,
                "distinct_nace_codes": len(st["codes"]),
                "active_countries_of_27": len(st["countries"]),
                "active_series": st["series"],
                "available_obs_2010_2026": st["obs"],
            })
        ext_rows.append({
            "dataset": ds,
            "s_adj": sadj,
            "unit": unit,
            "category": "REFERENCE_EU27_2020_C10_C33",
            "distinct_nace_codes": 24,
            "active_countries_of_27": 1,
            "active_series": 24,
            "available_obs_2010_2026": eu27_agg_obs,
        })
    pd.DataFrame(ext_rows).to_csv(REPORTS_DIR / "extended_nace_audit.csv", index=False, encoding="utf-8-sig")

    # [6/7] Generate Visualizations (reports/figures/)
    print("[6/7] Generating heatmaps and diagnostic figures")
    plot_availability_heatmap(
        mat_ipi,
        "Dostępność danych: Industrial Production Index (IPI: sts_inpr_m, SCA, I21)",
        f"Okno bazowe: 2010-01 – {ipi_max_ym} ({n_win_ipi} mies.) | Średnia 27×24: {mat_ipi.values.mean():.2f}% | Aktywne państwa: 20/27 (7 małych państw wyłączonych w EBS)",
        FIGURES_DIR / "heatmap_ipi_availability.png",
    )
    plot_availability_heatmap(
        mat_ppi,
        "Dostępność danych: Producer Price Index Total (PPI: sts_inpp_m, NSA, I21)",
        f"Okno bazowe: 2010-01 – {ppi_max_ym} ({len(win_ppi)} mies.) | Średnia 27×24: {mat_ppi.values.mean():.2f}% | Aktywne państwa: 21/27",
        FIGURES_DIR / "heatmap_ppi_availability.png",
    )
    plot_availability_heatmap(
        mat_ici,
        "Dostępność danych: Industrial Confidence Indicator podsektorowy (DG ECFIN SA, COF)",
        f"Okno bazowe: 2010-01 – {ecfin_max_ym} ({len(win_bcs)} mies.) | Średnia 27×24: {mat_ici.values.mean():.2f}% | Aktywne serie: 610/648 (krajowe ei_bsin_m_r2: 99,85%)",
        FIGURES_DIR / "heatmap_ici_availability.png",
    )
    plot_availability_heatmap(
        mat_pe,
        "Dostępność danych: Production Expectations podsektorowe (DG ECFIN SA, Q5)",
        f"Okno bazowe: 2010-01 – {ecfin_max_ym} ({len(win_bcs)} mies.) | Średnia 27×24: {mat_pe.values.mean():.2f}% | Aktywne serie: 610/648",
        FIGURES_DIR / "heatmap_production_expectations_availability.png",
    )
    plot_availability_heatmap(
        mat_ob,
        "Dostępność danych: Assessment of Order Books podsektorowe (DG ECFIN SA, Q2)",
        f"Okno bazowe: 2010-01 – {ecfin_max_ym} ({len(win_bcs)} mies.) | Średnia 27×24: {mat_ob.values.mean():.2f}% | Aktywne serie: 610/648",
        FIGURES_DIR / "heatmap_order_books_availability.png",
    )
    plot_availability_heatmap(
        mat_model_a,
        "Dostępność połączonego zbioru: Model A (IPI-only, Nowcasting h=0)",
        f"Okno bazowe: 2010-01 – {ipi_max_ym} | Łącznie {wf_now['model_a']:,} obserwacji ({mat_model_a.values.mean():.2f}% panelu 27×24) | 20/27 państw",
        FIGURES_DIR / "heatmap_model_a_availability.png",
    )
    plot_availability_heatmap(
        mat_model_b,
        "Dostępność połączonego zbioru: Model B pełny (IPI + PPI + BCS podsektorowy, h=0)",
        f"Okno bazowe: 2010-01 – {ipi_max_ym} | Łącznie {wf_now['model_b_full_sec']:,} obserwacji ({mat_model_b.values.mean():.2f}% panelu 27×24) | 19/27 państw",
        FIGURES_DIR / "heatmap_model_b_availability.png",
    )
    plot_availability_heatmap(
        mat_common,
        "Dostępność wspólnego zbioru porównawczego Model A vs Model B (Nowcasting h=0)",
        f"Okno bazowe: 2010-01 – {ipi_max_ym} | Identyczna próba {wf_now['model_b_full_sec']:,} obs. | 19/27 państw × 24 działy NACE ({sum(1 for v in mat_counts['common'].values() if v > 0)}/648 par)",
        FIGURES_DIR / "heatmap_common_sample_availability.png",
    )

    plot_country_completeness(country_df, FIGURES_DIR / "completeness_by_country.png")
    plot_sector_completeness(sector_df, FIGURES_DIR / "completeness_by_sector.png")
    plot_period_comparison(period_df, FIGURES_DIR / "period_comparison.png")
    plot_class_distribution(class_df, FIGURES_DIR / "class_distribution.png")

    # [7/7] Save Machine-Readable Summary for Cross-Checking Documentation
    # Agreement check CA vs SCA vs NSA vs Eurostat PCH_SM
    agree_ca_sca = [0, 0]
    agree_ca_nsa = [0, 0]
    agree_ca_pch = [0, 0]
    for k, vals in ipi_ca_num.items():
        for ym, v in vals.items():
            if ym < "2010-01":
                continue
            m12 = shift_ym(ym, -12)
            if m12 not in vals:
                continue
            y_ca = 1 if v < vals[m12] else 0
            if k in ipi_sca_num and ym in ipi_sca_num[k] and m12 in ipi_sca_num[k]:
                agree_ca_sca[0] += int(y_ca == (1 if ipi_sca_num[k][ym] < ipi_sca_num[k][m12] else 0))
                agree_ca_sca[1] += 1
            if k in ipi_nsa_num and ym in ipi_nsa_num[k] and m12 in ipi_nsa_num[k]:
                agree_ca_nsa[0] += int(y_ca == (1 if ipi_nsa_num[k][ym] < ipi_nsa_num[k][m12] else 0))
                agree_ca_nsa[1] += 1
            if k in ipi_pch_sm_num and ym in ipi_pch_sm_num[k]:
                agree_ca_pch[0] += int(y_ca == (1 if ipi_pch_sm_num[k][ym] < 0 else 0))
                agree_ca_pch[1] += 1

    # Availability class counts for each 648 matrix
    def tier_counts(mat: pd.DataFrame) -> dict[str, int]:
        c = Counter(classify_availability(float(v)) for v in mat.values.flatten())
        return dict(c)

    # Flag summary in baseline 2010-2026
    flag_summary = {}
    for ind in ["IPI_SCA_I21", "IPI_CA_I21", "PPI_TOTAL_NSA_I21", "PPI_DOM_NSA_I21", "PPI_NDOM_NSA_I21", "ICI_COF_SA", "BS-ICI_SA"]:
        sub = avail_df[avail_df["indicator"] == ind]
        flag_summary[ind] = {
            "available_obs": int(sub["available_obs"].sum()),
            "missing_obs": int(sub["missing_obs"].sum()),
            "confidential_obs": int(sub["confidential_obs"].sum()),
            "not_applicable_obs": int(sub["not_applicable_obs"].sum()),
            "provisional_obs": int(sub["provisional_obs"].sum()),
            "estimated_obs": int(sub["estimated_obs"].sum()),
            "definition_differs_obs": int(sub["definition_differs_obs"].sum()),
            "break_obs": int(sub["break_obs"].sum()),
            "low_reliability_obs": int(sub["low_reliability_obs"].sum()),
            "trailing_unpublished_obs": int(sub["trailing_unpublished_obs"].sum()),
            "historical_missing_obs": int(sub["historical_missing_obs"].sum()),
            "duplicate_obs": int(sub["duplicate_obs"].sum()),
        }

    summary = {
        "audit_run_utc": datetime.now(timezone.utc).isoformat(),
        "audit_reference_date": audit_date_str,
        "latest_months": {
            "ipi": ipi_max_ym,
            "ppi": ppi_max_ym,
            "bcs_country": bcs_ctry_max_ym,
            "bcs_sectoral": ecfin_max_ym,
        },
        "window_months_2010_2026": {
            "ipi": len(win_ipi),
            "ppi": len(win_ppi),
            "bcs": len(win_bcs),
        },
        "matrix_mean_completeness_pct": {
            "ipi_sca_i21": round(float(mat_ipi.values.mean()), 2),
            "ppi_total_i21": round(float(mat_ppi.values.mean()), 2),
            "ici_sectoral": round(float(mat_ici.values.mean()), 2),
            "prod_exp_sectoral": round(float(mat_pe.values.mean()), 2),
            "order_books_sectoral": round(float(mat_ob.values.mean()), 2),
            "ici_country_ei_bsin": round(float(mat_ctry_bcs["BS-ICI_SA"].mean()), 2),
            "model_a_nowcast": round(float(mat_model_a.values.mean()), 2),
            "model_b_sectoral_nowcast": round(float(mat_model_b.values.mean()), 2),
            "model_b_country_nowcast": round(float(mat_model_b_ctry.values.mean()), 2),
            "common_sample_nowcast": round(float(mat_common.values.mean()), 2),
        },
        "tier_distributions": {
            "ipi": tier_counts(mat_ipi),
            "ppi": tier_counts(mat_ppi),
            "ici_sectoral": tier_counts(mat_ici),
            "prod_exp_sectoral": tier_counts(mat_pe),
            "order_books_sectoral": tier_counts(mat_ob),
            "model_a": tier_counts(mat_model_a),
            "model_b_sectoral": tier_counts(mat_model_b),
            "common_sample": tier_counts(mat_common),
        },
        "target_agreement_pct": {
            "ca_vs_sca": round(100.0 * agree_ca_sca[0] / max(1, agree_ca_sca[1]), 2),
            "ca_vs_nsa": round(100.0 * agree_ca_nsa[0] / max(1, agree_ca_nsa[1]), 2),
            "ca_vs_eurostat_pch_sm": round(100.0 * agree_ca_pch[0] / max(1, agree_ca_pch[1]), 4),
        },
        "class_distribution_2010_2026": {
            "all_ipi_target": {
                "y0": y_overall_2010[0],
                "y1": y_overall_2010[1],
                "y1_pct": round(100.0 * y_overall_2010[1] / max(1, sum(y_overall_2010.values())), 2),
            },
            "common_sample": {
                "y0": y_common_2010[0],
                "y1": y_common_2010[1],
                "y1_pct": round(100.0 * y_common_2010[1] / max(1, sum(y_common_2010.values())), 2),
            },
        },
        "waterfall_nowcast_2010_2026": dict(wf_now),
        "waterfall_forecast_2010_2026": dict(wf_fcst),
        "waterfall_nowcast_2005_2026": dict(wf_now_2005),
        "chronological_splits": {k: dict(v) for k, v in split_counts.items()},
        "variant_2_high_comp_sectors": sorted(high_comp_sectors),
        "variant_3_pair_count": len(v3_pairs),
        "variant_3_obs": v3_common,
        "flag_summary_2010_2026": flag_summary,
    }
    (REPORTS_DIR / "audit_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("[7/7] Audit completed.")
    print(json.dumps(summary["matrix_mean_completeness_pct"], indent=2))
    print("Waterfall Nowcast 2010-2026:", dict(wf_now))
    print("Waterfall Forecast 2010-2026:", dict(wf_fcst))
    print("Waterfall Nowcast 2005-2026:", dict(wf_now_2005))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audyt dostępności danych dla European Industrial Early Warning System.")
    parser.add_argument("--download", action="store_true", help="Force re-download of all raw datasets from official APIs.")
    parser.add_argument("--offline", action="store_true", help="Run strictly offline using cached files in data/raw/.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_audit(download=args.download, offline=args.offline)
