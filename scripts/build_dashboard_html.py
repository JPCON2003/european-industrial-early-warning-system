#!/usr/bin/env python3
"""
Generator samodzielnego, interaktywnego dashboardu HTML w stonowanej
stylistyce biznesowej (biel i jasne odcienie szarości).

Zapisuje identyczny plik w dwóch lokalizacjach:
  - reports/dashboard.html (podgląd lokalny)
  - docs/index.html        (publikacja przez GitHub Pages)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = PROJECT_ROOT / "reports"
DOCS_DIR = PROJECT_ROOT / "docs"
OUT_REPORT_HTML = REPORTS_DIR / "dashboard.html"
OUT_PAGES_HTML = DOCS_DIR / "index.html"

APPROVED_COUNTRIES = [
    ("AT", "Austria"), ("BE", "Belgia"), ("BG", "Bułgaria"), ("CZ", "Czechy"),
    ("DK", "Dania"), ("FI", "Finlandia"), ("FR", "Francja"), ("EL", "Grecja"),
    ("ES", "Hiszpania"), ("NL", "Holandia"), ("LT", "Litwa"), ("DE", "Niemcy"),
    ("PL", "Polska"), ("PT", "Portugalia"), ("RO", "Rumunia"), ("SE", "Szwecja"),
    ("HU", "Węgry"), ("IT", "Włochy"),
]

NACE24 = [
    ("C10", "Artykuły spożywcze"), ("C11", "Napoje"), ("C12", "Wyroby tytoniowe"),
    ("C13", "Tekstylia"), ("C14", "Odzież"), ("C15", "Skóry i obuwie"),
    ("C16", "Przemysł drzewny"), ("C17", "Papier"), ("C18", "Poligrafia"),
    ("C19", "Koks i rafinacja ropy"), ("C20", "Chemikalia"), ("C21", "Farmaceutyki"),
    ("C22", "Guma i tworzywa"), ("C23", "Surowce niemetaliczne"), ("C24", "Produkcja metali"),
    ("C25", "Wyroby metalowe"), ("C26", "Elektronika i komputery"), ("C27", "Urządzenia elektryczne"),
    ("C28", "Maszyny i urządzenia"), ("C29", "Pojazdy samochodowe"), ("C30", "Pozostały transp."),
    ("C31", "Meble"), ("C32", "Pozostała produkcja"), ("C33", "Naprawa maszyn"),
]


def sanitize_for_json(obj: Any) -> Any:
    """Konwertuje NaN/Inf do None, aby wygenerować poprawny standard JSON."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_for_json(v) for v in obj]
    return obj


def build_html() -> None:
    live_df = pd.read_csv(REPORTS_DIR / "live_forecasts_latest.csv")
    hist_df = pd.read_csv(REPORTS_DIR / "historical_predictions_recent.csv")
    comp_df = pd.read_csv(REPORTS_DIR / "final_model_comparison.csv")
    coef_df = pd.read_csv(REPORTS_DIR / "final_coefficients_and_odds_ratios.csv")
    ctry_m = pd.read_csv(REPORTS_DIR / "final_country_metrics.csv")
    mfg_c_path = REPORTS_DIR / "production_levels_manufacturing_c.csv"
    mfg_c_df = pd.read_csv(mfg_c_path) if mfg_c_path.exists() else pd.DataFrame()
    summary = json.loads((REPORTS_DIR / "final_evaluation_summary.json").read_text(encoding="utf-8"))

    target_ym = str(summary["live_latest"]["target_month"])
    generated_date = str(summary["live_latest"]["generated_date"])

    hist_map: dict[str, list[list]] = {}
    has_ipi_lvl = "ipi_level_sca" in hist_df.columns
    for (c, s), grp in hist_df.groupby(["country", "sector"]):
        g = grp.sort_values("date")
        hist_map[f"{c}|{s}"] = [
            [
                r["date"],
                round(float(r["prob_model_b_pct"]), 1),
                round(float(r["prob_model_a_pct"]), 1),
                int(r["y_decline_yoy"]),
                round(float(r["ipi_level_sca"]), 1) if (has_ipi_lvl and pd.notna(r["ipi_level_sca"])) else None,
            ]
            for _, r in g.iterrows()
        ]

    mfg_c_payload: dict[str, Any] = {"dates": [], "series": {}}
    if not mfg_c_df.empty:
        mfg_c_payload["dates"] = mfg_c_df["date"].tolist()
        for code in ["PL", "DE", "EU27_2020", "ES", "FR", "IT"]:
            if code in mfg_c_df.columns:
                mfg_c_payload["series"][code] = [
                    round(float(v), 1) if pd.notna(v) else None for v in mfg_c_df[code].tolist()
                ]

    live_records = live_df.to_dict(orient="records")
    te_comp = comp_df[
        (comp_df["regime"] == "test_2025_plus")
        & ((comp_df["calibrated"] == True) | (comp_df["model"] == "Naive_Persistence"))
    ].to_dict(orient="records")
    coef_h0 = coef_df[(coef_df["horizon"] == "nowcast_h0") & (coef_df["model"] == "Model_B_Full")].to_dict(orient="records")
    ctry_h0 = ctry_m[ctry_m["horizon"] == "nowcast_h0"].sort_values("model_b_roc_auc", ascending=False).to_dict(orient="records")

    payload = sanitize_for_json({
        "target_month": target_ym,
        "generated_date": generated_date,
        "countries": APPROVED_COUNTRIES,
        "sectors": NACE24,
        "live": live_records,
        "hist": hist_map,
        "mfg_c": mfg_c_payload,
        "test_comp": te_comp,
        "coef_h0": coef_h0,
        "country_metrics": ctry_h0,
        "summary": summary,
    })
    payload_json = json.dumps(payload, ensure_ascii=False, allow_nan=False)

    html = f"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>European Industrial Early Warning System ({target_ym})</title>
<style>
  :root {{
    --bg: #f5f6f8;
    --surface: #ffffff;
    --surface-alt: #f9fafb;
    --border: #e5e7eb;
    --border-strong: #d1d5db;
    --text: #111827;
    --text-secondary: #4b5563;
    --muted: #6b7280;
    --accent: #1f2937;
    --accent-soft: #f3f4f6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    font-variant-numeric: tabular-nums;
  }}
  header {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 22px 32px 18px;
  }}
  .header-inner {{
    max-width: 1440px;
    margin: 0 auto;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    flex-wrap: wrap;
  }}
  header h1 {{
    margin: 0 0 4px 0;
    font-size: 21px;
    font-weight: 700;
    letter-spacing: -0.3px;
    color: var(--text);
  }}
  header p {{
    margin: 0;
    color: var(--text-secondary);
    font-size: 13px;
  }}
  .meta-tag {{
    display: inline-block;
    padding: 5px 11px;
    border: 1px solid var(--border-strong);
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    background: var(--surface-alt);
    color: var(--text);
    white-space: nowrap;
  }}
  nav {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 0 32px;
  }}
  .nav-inner {{
    max-width: 1440px;
    margin: 0 auto;
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }}
  nav button {{
    background: transparent;
    color: var(--text-secondary);
    border: none;
    border-bottom: 2px solid transparent;
    padding: 13px 16px;
    cursor: pointer;
    font-weight: 600;
    font-size: 13.5px;
    transition: color 0.15s, border-color 0.15s;
  }}
  nav button:hover {{ color: var(--text); }}
  nav button.active {{
    color: var(--text);
    border-bottom-color: var(--accent);
  }}
  main {{
    max-width: 1440px;
    margin: 0 auto;
    padding: 24px 32px 48px;
  }}
  .tab {{ display: none; }}
  .tab.active {{ display: block; }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(215px, 1fr));
    gap: 14px;
    margin-bottom: 22px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 18px;
  }}
  .kpi-red {{ border-left: 3px solid #9e2a2b; }}
  .kpi-amber {{ border-left: 3px solid #d99b26; }}
  .kpi-green {{ border-left: 3px solid #3d8b5b; }}
  .kpi .lbl {{
    font-size: 11.5px;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.45px;
    font-weight: 600;
  }}
  .kpi .val {{
    font-size: 27px;
    font-weight: 700;
    margin-top: 5px;
    color: var(--text);
  }}
  .kpi .sub {{
    font-size: 12px;
    color: var(--text-secondary);
    margin-top: 3px;
  }}
  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 20px 22px;
    margin-bottom: 20px;
  }}
  .card h2 {{
    margin: 0 0 6px 0;
    font-size: 15.5px;
    font-weight: 700;
    color: var(--text);
  }}
  .card .hint {{
    margin: 0 0 14px 0;
    color: var(--muted);
    font-size: 12.5px;
  }}
  .legend-row {{
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
    margin-bottom: 12px;
    font-size: 11.5px;
    color: var(--text-secondary);
    align-items: center;
  }}
  .swatch {{
    display: inline-block;
    width: 12px;
    height: 12px;
    border-radius: 2px;
    border: 1px solid var(--border-strong);
    vertical-align: -2px;
    margin-right: 5px;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1.25fr 1fr;
    gap: 20px;
  }}
  @media (max-width: 1024px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
  .heatmap-wrap {{ overflow-x: auto; }}
  table.hm {{
    border-collapse: separate;
    border-spacing: 2px;
    width: 100%;
    font-size: 11px;
  }}
  table.hm th {{
    padding: 6px 3px;
    color: var(--text-secondary);
    font-weight: 600;
    text-align: center;
  }}
  table.hm th.row-h {{
    text-align: left;
    white-space: nowrap;
    padding-right: 10px;
    color: var(--text);
    font-weight: 600;
  }}
  table.hm td {{
    text-align: center;
    padding: 5px 2px;
    border-radius: 3px;
    font-weight: 600;
    cursor: pointer;
    min-width: 38px;
    border: 1px solid transparent;
    transition: outline 0.1s;
  }}
  table.hm td:hover {{
    outline: 2px solid #111827;
    position: relative;
    z-index: 2;
  }}
  table.hm td.na {{
    background: #fafafa;
    color: #9ca3af;
    cursor: default;
    font-weight: 400;
    border: 1px dashed #e5e7eb;
  }}
  table.hm td.na:hover {{ outline: none; }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
  }}
  table.data th, table.data td {{
    padding: 8px 10px;
    border-bottom: 1px solid var(--border);
    text-align: left;
  }}
  table.data th {{
    color: var(--muted);
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.35px;
    background: var(--surface-alt);
  }}
  table.data tbody tr:hover {{ background: var(--surface-alt); }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 11.5px;
    font-weight: 700;
  }}
  .pill-hi {{ background: #fee2e2; color: #9e2a2b; border: 1px solid #fecaca; }}
  .pill-md {{ background: #fef3c7; color: #854d0e; border: 1px solid #fde68a; }}
  .pill-lo {{ background: #dcfce7; color: #166534; border: 1px solid #bbf7d0; }}
  .chart-title {{ font-size: 13.5px; font-weight: 700; color: var(--text); margin: 16px 0 6px; }}
  .chart-sub {{ font-size: 12px; color: var(--muted); margin: 0 0 8px; }}
  .controls {{
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 18px;
    align-items: center;
  }}
  label {{ font-size: 13px; color: var(--text-secondary); font-weight: 600; }}
  select {{
    margin-left: 6px;
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border-strong);
    padding: 7px 12px;
    border-radius: 6px;
    font-size: 13px;
  }}
  .chart-box {{ width: 100%; overflow-x: auto; }}
  .bar-bg {{
    background: #f3f4f6;
    border: 1px solid #e5e7eb;
    border-radius: 4px;
    height: 9px;
    width: 115px;
    display: inline-block;
    vertical-align: middle;
    margin-right: 8px;
    overflow: hidden;
  }}
  .bar-fill {{ height: 100%; background: #374151; }}
  .row-highlight {{ background: #f3f4f6; font-weight: 700; }}
  footer {{
    text-align: center;
    color: var(--muted);
    font-size: 12px;
    padding: 20px;
    border-top: 1px solid var(--border);
    background: var(--surface);
  }}
</style>
</head>
<body>
<header>
  <div class="header-inner">
    <div>
      <h1>European Industrial Early Warning System</h1>
      <p>Monitorowanie ryzyka spadku produkcji przemysłowej (r/r) w 18 państwach UE i 24 działach NACE Rev. 2 | Źródła: Eurostat &amp; KE DG ECFIN (CC BY 4.0)</p>
    </div>
    <div class="meta-tag">Prognoza bieżąca: {target_ym} | Aktualizacja: {generated_date}</div>
  </div>
</header>

<nav>
  <div class="nav-inner">
    <button class="active" onclick="showTab('tab-live', this)">Alerty bieżące ({target_ym})</button>
    <button onclick="showTab('tab-drill', this)">Analiza kraju i działu</button>
    <button onclick="showTab('tab-models', this)">Ewaluacja modeli (A vs B)</button>
  </div>
</nav>

<main>
  <section id="tab-live" class="tab active">
    <div class="kpis" id="kpi-live"></div>
    <div class="card">
      <h2>Macierz ryzyka spadku produkcji: 18 państw UE x 24 działy NACE ({target_ym})</h2>
      <p class="hint">Kliknięcie komórki otwiera szczegółową historię 2020-{target_ym[:4]} dla wybranej pary. Znak „-” oznacza brak publikacji lub dane poufne w Eurostacie.</p>
      <div class="legend-row">
        <span><span class="swatch" style="background:#3d8b5b;border-color:#3d8b5b"></span>&lt; 20% (bardzo niskie)</span>
        <span><span class="swatch" style="background:#b7dfc5;border-color:#94cfa9"></span>20-35% (niskie)</span>
        <span><span class="swatch" style="background:#fbf3c4;border-color:#e8dc96"></span>35-50% (umiarkowane)</span>
        <span><span class="swatch" style="background:#f4d078;border-color:#e0b752"></span>50-65% (podwyższone)</span>
        <span><span class="swatch" style="background:#d96b6b;border-color:#c95555"></span>65-80% (wysokie)</span>
        <span><span class="swatch" style="background:#9e2a2b;border-color:#9e2a2b"></span>&ge; 80% (bardzo wysokie)</span>
      </div>
      <div class="heatmap-wrap" id="heatmap-container"></div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h2>Najbardziej zagrożone pary kraj-sektor ({target_ym}, Model B)</h2>
        <div style="overflow-x:auto"><table class="data" id="tbl-top-risk"></table></div>
      </div>
      <div class="card">
        <h2>Ranking 18 państw UE wg średniego ryzyka spadku</h2>
        <div style="overflow-x:auto"><table class="data" id="tbl-country-risk"></table></div>
      </div>
    </div>
    <div class="card">
      <h2>Poziom produkcji przemysłowej w głównych gospodarkach UE (przetwórstwo ogółem C, 2021 = 100)</h2>
      <p class="hint">Oficjalny wyrównany sezonowo indeks IPI Eurostatu (sekcja C, rok bazowy 2021 = 100). Wykres poglądowy obrazuje różnice w kondycji przemysłu głównych gospodarek od 2015 r.</p>
      <div class="chart-box" id="svg-eu-mfg"></div>
    </div>
  </section>

  <section id="tab-drill" class="tab">
    <div class="card">
      <h2>Szczegóły wybranego państwa i działu NACE</h2>
      <div class="controls">
        <label>Państwo: <select id="sel-country"></select></label>
        <label>Dział NACE: <select id="sel-sector"></select></label>
      </div>
      <div class="kpis" id="kpi-drill"></div>
      <div class="chart-title">Poziom produkcji przemysłowej: indeks IPI (2021 = 100, wyrównany sezonowo)</div>
      <p class="chart-sub">Rzeczywisty poziom produkcji w wybranym dziale od 2020 r. Przerywana linia oznacza poziom bazowy z 2021 r. (100), a delikatne tło miesiące spadku r/r.</p>
      <div class="chart-box" id="svg-ipi-level"></div>
      <div class="chart-title">Prawdopodobieństwo spadku produkcji r/r wg modeli (0-100%)</div>
      <p class="chart-sub">Strefy ryzyka w tle: zielona (&lt;35%), żółta (35-65%), czerwona (&ge;65%). Punkt końcowy to bieżąca prognoza na {target_ym}.</p>
      <div class="chart-box" id="svg-timeline"></div>
    </div>
    <div class="card">
      <h2>Ostatnie 18 miesięcy (prognozy out-of-sample vs rzeczywisty wynik IPI)</h2>
      <div style="overflow-x:auto"><table class="data" id="tbl-drill-hist"></table></div>
    </div>
  </section>

  <section id="tab-models" class="tab">
    <div class="kpis" id="kpi-models"></div>
    <div class="card">
      <h2>Porównanie modeli na zbiorze testowym (od 2025 r., skalibrowane)</h2>
      <p class="hint">Wszystkie modele oceniono na identycznej próbie testowej dla każdego horyzontu (Nowcasting h=0 oraz Forecasting h=1).</p>
      <div style="overflow-x:auto"><table class="data" id="tbl-test-comp"></table></div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h2>Współczynniki, VIF i ilorazy szans (Model B pełny, h=0)</h2>
        <p class="hint">Wszystkie zmienne ciągłe spełniają warunek VIF &lt; 2. OR &lt; 1 obniża ryzyko spadku, OR &gt; 1 je podnosi.</p>
        <div style="overflow-x:auto"><table class="data" id="tbl-coefs"></table></div>
      </div>
      <div class="card">
        <h2>Skuteczność out-of-sample wg państw (Test, h=0)</h2>
        <div style="overflow-x:auto"><table class="data" id="tbl-ctry-auc"></table></div>
      </div>
    </div>
  </section>
</main>

<footer>
  European Industrial Early Warning System | Projekt MIESI SGH w Warszawie | Źródła: Eurostat (sts_inpr_m, sts_inpp_m, ei_bsin_m_r2) oraz KE DG ECFIN (BCS), licencja CC BY 4.0.
</footer>

<script>
const DATA = {payload_json};

function riskStyle(p) {{
  if (p >= 80) return {{ bg: '#9e2a2b', fg: '#ffffff', bd: '#8a2223' }};
  if (p >= 65) return {{ bg: '#d96b6b', fg: '#ffffff', bd: '#c95555' }};
  if (p >= 50) return {{ bg: '#f4d078', fg: '#4a3204', bd: '#e6be5c' }};
  if (p >= 35) return {{ bg: '#fbf3c4', fg: '#544308', bd: '#ede2a2' }};
  if (p >= 20) return {{ bg: '#b7dfc5', fg: '#143622', bd: '#9bcfae' }};
  return {{ bg: '#3d8b5b', fg: '#ffffff', bd: '#33774d' }};
}}

function barColor(p) {{
  if (p >= 65) return '#9e2a2b';
  if (p >= 50) return '#d99b26';
  if (p >= 35) return '#d4b445';
  return '#3d8b5b';
}}

function pillHtml(p) {{
  if (p >= 65) return `<span class="pill pill-hi">${{p.toFixed(1)}}%</span>`;
  if (p >= 35) return `<span class="pill pill-md">${{p.toFixed(1)}}%</span>`;
  return `<span class="pill pill-lo">${{p.toFixed(1)}}%</span>`;
}}

function showTab(id, btn) {{
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  if (btn) btn.classList.add('active');
}}

const liveMap = {{}};
DATA.live.forEach(r => {{ liveMap[r.country + '|' + r.sector] = r; }});

(function renderLiveKPIs() {{
  const lv = DATA.summary.live_latest;
  const h0b = DATA.test_comp.find(r => r.horizon === 'nowcast_h0' && r.model === 'Model_B_Full');
  document.getElementById('kpi-live').innerHTML = `
    <div class="kpi"><div class="lbl">Średnie ryzyko spadku (UE-18)</div><div class="val">${{lv.mean_risk_model_b_pct.toFixed(1)}}%</div><div class="sub">Prognoza na ${{lv.target_month}} (${{lv.total_scored_pairs}} par)</div></div>
    <div class="kpi kpi-red"><div class="lbl">Wysokie ryzyko (&ge;65%)</div><div class="val" style="color:#9e2a2b">${{lv.high_risk_ge65_count}}</div><div class="sub">Par kraj-branża w strefie alarmowej</div></div>
    <div class="kpi kpi-amber"><div class="lbl">Ryzyko umiarkowane (35-65%)</div><div class="val" style="color:#854d0e">${{lv.moderate_risk_35_65_count}}</div><div class="sub">Par o sygnale niejednoznacznym</div></div>
    <div class="kpi kpi-green"><div class="lbl">Niskie ryzyko (&lt;35%)</div><div class="val" style="color:#2d6a4f">${{lv.low_risk_lt35_count}}</div><div class="sub">Par z przewagą wzrostu produkcji</div></div>
    <div class="kpi"><div class="lbl">Jakość Modelu B (Test, h=0)</div><div class="val">${{h0b.roc_auc.toFixed(3)}}</div><div class="sub">ROC-AUC | Trafność ${{h0b.accuracy_pct.toFixed(1)}}% | Brier ${{h0b.brier_score.toFixed(3)}}</div></div>
  `;
}})();

(function renderHeatmap() {{
  let html = '<table class="hm"><thead><tr><th class="row-h">Państwo / Dział</th>';
  DATA.sectors.forEach(([code, name]) => {{ html += `<th title="${{code}}: ${{name}}">${{code}}</th>`; }});
  html += '</tr></thead><tbody>';
  DATA.countries.forEach(([cc, cname]) => {{
    html += `<tr><th class="row-h">${{cc}} - ${{cname}}</th>`;
    DATA.sectors.forEach(([sc, sname]) => {{
      const rec = liveMap[cc + '|' + sc];
      if (!rec) {{
        html += `<td class="na" title="${{cname}} / ${{sc}} (${{sname}}): brak lub dane poufne w Eurostacie">-</td>`;
      }} else {{
        const c = riskStyle(rec.prob_model_b_pct);
        html += `<td style="background:${{c.bg}};color:${{c.fg}};border-color:${{c.bd}}" title="${{cname}} - ${{sc}} (${{sname}}): Model B = ${{rec.prob_model_b_pct.toFixed(1)}}% (Model A = ${{rec.prob_model_a_pct.toFixed(1)}}%), ICI = ${{rec.industry_confidence}} pp" onclick="openPair('${{cc}}','${{sc}}')">${{Math.round(rec.prob_model_b_pct)}}%</td>`;
      }}
    }});
    html += '</tr>';
  }});
  html += '</tbody></table>';
  document.getElementById('heatmap-container').innerHTML = html;
}})();

(function renderTables() {{
  let th = '<thead><tr><th>Kraj</th><th>Branża</th><th>Model B</th><th>Model A</th><th>Efekt bazy IPI</th><th>ICI (pp)</th></tr></thead><tbody>';
  DATA.live.slice(0, 15).forEach(r => {{
    th += `<tr style="cursor:pointer" onclick="openPair('${{r.country}}','${{r.sector}}')">
      <td><b>${{r.country}}</b> (${{r.country_name_pl}})</td>
      <td><b>${{r.sector}}</b> - ${{r.sector_name_pl}}</td>
      <td>${{pillHtml(r.prob_model_b_pct)}}</td>
      <td>${{r.prob_model_a_pct.toFixed(1)}}%</td>
      <td>${{r.ipi_carryover_pct >= 0 ? '+' : ''}}${{r.ipi_carryover_pct.toFixed(1)}}%</td>
      <td>${{r.industry_confidence >= 0 ? '+' : ''}}${{r.industry_confidence.toFixed(1)}}</td>
    </tr>`;
  }});
  document.getElementById('tbl-top-risk').innerHTML = th + '</tbody>';

  const byC = {{}};
  DATA.live.forEach(r => {{
    if (!byC[r.country]) byC[r.country] = {{ code: r.country, name: r.country_name_pl, vals: [], hi: 0 }};
    byC[r.country].vals.push(r.prob_model_b_pct);
    if (r.prob_model_b_pct >= 65) byC[r.country].hi += 1;
  }});
  const cList = Object.values(byC).map(x => ({{
    ...x, avg: x.vals.reduce((a,b) => a+b, 0) / x.vals.length, n: x.vals.length
  }})).sort((a,b) => b.avg - a.avg);

  let ch = '<thead><tr><th>Państwo</th><th>Średnie ryzyko</th><th>Branże &ge;65%</th><th>Ocenione</th></tr></thead><tbody>';
  cList.forEach(c => {{
    ch += `<tr>
      <td><b>${{c.code}}</b> - ${{c.name}}</td>
      <td><span class="bar-bg"><span class="bar-fill" style="width:${{c.avg.toFixed(0)}}%;background:${{barColor(c.avg)}}"></span></span><b>${{c.avg.toFixed(1)}}%</b></td>
      <td>${{c.hi}}</td>
      <td>${{c.n}}/24</td>
    </tr>`;
  }});
  document.getElementById('tbl-country-risk').innerHTML = ch + '</tbody>';
}})();

(function renderEuMfgChart() {{
  const box = document.getElementById('svg-eu-mfg');
  if (!DATA.mfg_c || !DATA.mfg_c.dates || !DATA.mfg_c.dates.length) {{
    box.innerHTML = '<p style="color:#6b7280;font-size:12px">Brak danych zagregowanych sekcji C.</p>';
    return;
  }}
  const dates = DATA.mfg_c.dates;
  const cfg = [
    ['PL', 'Polska (PL)', '#3d8b5b', '', 2.4],
    ['DE', 'Niemcy (DE)', '#9e2a2b', '', 2.4],
    ['EU27_2020', 'UE-27', '#111827', '5,3', 2.0],
    ['ES', 'Hiszpania (ES)', '#b45309', '', 1.7],
    ['FR', 'Francja (FR)', '#2563eb', '', 1.7],
    ['IT', 'Włochy (IT)', '#7c3aed', '', 1.7],
  ];
  let allVals = [100];
  cfg.forEach(([k]) => {{
    (DATA.mfg_c.series[k] || []).forEach(v => {{ if (v !== null) allVals.push(v); }});
  }});
  const minV = Math.floor((Math.min(...allVals) - 4) / 10) * 10;
  const maxV = Math.ceil((Math.max(...allVals) + 4) / 10) * 10;
  const W = 1080, H = 295, padL = 48, padR = 24, padT = 30, padB = 36;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const xPos = i => padL + (i / Math.max(1, dates.length - 1)) * plotW;
  const yPos = v => padT + (1 - (v - minV) / Math.max(1, maxV - minV)) * plotH;

  let svg = `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;max-width:1180px;background:#ffffff;border-radius:6px;border:1px solid #e5e7eb">`;
  for (let gv = minV; gv <= maxV; gv += 10) {{
    const yy = yPos(gv);
    const isBase = gv === 100;
    svg += `<line x1="${{padL}}" y1="${{yy.toFixed(1)}}" x2="${{W-padR}}" y2="${{yy.toFixed(1)}}" stroke="${{isBase ? '#6b7280' : '#e5e7eb'}}" stroke-width="${{isBase ? 1.2 : 1}}" stroke-dasharray="${{isBase ? '4,3' : 'none'}}"/>`;
    svg += `<text x="${{padL-6}}" y="${{(yy+4).toFixed(1)}}" fill="${{isBase ? '#111827' : '#6b7280'}}" font-size="10" font-weight="${{isBase ? '700' : '400'}}" text-anchor="end">${{gv}}</text>`;
  }}
  let legX = padL + 4;
  cfg.forEach(([k, lbl, col, dash, lw]) => {{
    const arr = DATA.mfg_c.series[k] || [];
    let seg = [];
    let lastVal = null;
    arr.forEach((v, i) => {{
      if (v !== null) {{
        seg.push(`${{xPos(i).toFixed(1)}},${{yPos(v).toFixed(1)}}`);
        lastVal = v;
      }}
    }});
    if (seg.length) {{
      svg += `<polyline fill="none" stroke="${{col}}" stroke-width="${{lw}}" ${{dash ? `stroke-dasharray="${{dash}}"` : ''}} points="${{seg.join(' ')}}"/>`;
      const txt = `${{lbl}}: ${{lastVal.toFixed(1)}}`;
      svg += `<line x1="${{legX}}" y1="14" x2="${{legX+14}}" y2="14" stroke="${{col}}" stroke-width="${{lw}}" ${{dash ? `stroke-dasharray="${{dash}}"` : ''}}/>`;
      svg += `<text x="${{legX+19}}" y="18" fill="#111827" font-size="10.5" font-weight="600">${{txt}}</text>`;
      legX += Math.max(115, txt.length * 6.5 + 32);
    }}
  }});
  dates.forEach((d, i) => {{
    if (d.endsWith('-01') || i === dates.length - 1) {{
      svg += `<text x="${{xPos(i).toFixed(1)}}" y="${{H-12}}" fill="#6b7280" font-size="10" text-anchor="middle">${{d.endsWith('-01') ? d.slice(0,4) : d}}</text>`;
    }}
  }});
  svg += '</svg>';
  box.innerHTML = svg;
}})();

const selC = document.getElementById('sel-country');
const selS = document.getElementById('sel-sector');
DATA.countries.forEach(([cc, cname]) => {{
  const o = document.createElement('option');
  o.value = cc; o.textContent = `${{cc}} - ${{cname}}`;
  if (cc === 'PL') o.selected = true;
  selC.appendChild(o);
}});

function populateSectors(cc, preferSec) {{
  selS.innerHTML = '';
  const avail = DATA.sectors.filter(([sc]) => liveMap[cc + '|' + sc]);
  avail.forEach(([sc, sname]) => {{
    const o = document.createElement('option');
    o.value = sc; o.textContent = `${{sc}} - ${{sname}}`;
    if (preferSec && sc === preferSec) o.selected = true;
    selS.appendChild(o);
  }});
  renderDrilldown();
}}

function openPair(cc, sc) {{
  selC.value = cc;
  populateSectors(cc, sc);
  showTab('tab-drill', document.querySelectorAll('nav button')[1]);
}}

selC.addEventListener('change', () => populateSectors(selC.value));
selS.addEventListener('change', renderDrilldown);

function renderDrilldown() {{
  const cc = selC.value;
  const sc = selS.value;
  const rec = liveMap[cc + '|' + sc];
  if (!rec) return;
  const hist = DATA.hist[cc + '|' + sc] || [];

  document.getElementById('kpi-drill').innerHTML = `
    <div class="kpi"><div class="lbl">Prognoza Model B (${{rec.date}})</div><div class="val">${{pillHtml(rec.prob_model_b_pct)}}</div><div class="sub">${{rec.risk_tier}} (${{rec.horizon_used}})</div></div>
    <div class="kpi"><div class="lbl">Prognoza Model A (IPI)</div><div class="val">${{rec.prob_model_a_pct.toFixed(1)}}%</div><div class="sub">Różnica B vs A: ${{rec.prob_diff_b_minus_a_pp >= 0 ? '+' : ''}}${{rec.prob_diff_b_minus_a_pp.toFixed(1)}} pp</div></div>
    <div class="kpi"><div class="lbl">Efekt bazy IPI</div><div class="val">${{rec.ipi_carryover_pct >= 0 ? '+' : ''}}${{rec.ipi_carryover_pct.toFixed(1)}}%</div><div class="sub">Ostatnie IPI r/r: ${{rec.ipi_yoy >= 0 ? '+' : ''}}${{rec.ipi_yoy.toFixed(1)}}%</div></div>
    <div class="kpi"><div class="lbl">Ceny PPI r/r</div><div class="val">${{rec.ppi_yoy >= 0 ? '+' : ''}}${{rec.ppi_yoy.toFixed(1)}}%</div><div class="sub">Roczna dynamika cen producentów</div></div>
    <div class="kpi"><div class="lbl">Koniunktura (ICI)</div><div class="val">${{rec.industry_confidence >= 0 ? '+' : ''}}${{rec.industry_confidence.toFixed(1)}}</div><div class="sub">Zamówienia Q2: ${{rec.order_books}} | Oczek. Q5: ${{rec.production_expectations}}</div></div>
  `;

  const pts = hist.concat([[rec.date, rec.prob_model_b_pct, rec.prob_model_a_pct, null, null]]);
  const W = 980, padL = 48, padR = 24, padT = 26, padB = 36;
  const plotW = W - padL - padR;
  const xPos = i => padL + (i / Math.max(1, pts.length - 1)) * plotW;

  // Wykres 1: Rzeczywisty poziom produkcji przemysłowej (indeks IPI, 2021 = 100)
  const ipiVals = hist.map(p => p[4]).filter(v => v !== null && v !== undefined);
  const ipiBox = document.getElementById('svg-ipi-level');
  if (ipiVals.length >= 2) {{
    const H1 = 235;
    const pH1 = H1 - padT - padB;
    const lo1 = Math.floor((Math.min(100, ...ipiVals) - 4) / 10) * 10;
    const hi1 = Math.ceil((Math.max(100, ...ipiVals) + 4) / 10) * 10;
    const y1 = v => padT + (1 - (v - lo1) / Math.max(1, hi1 - lo1)) * pH1;
    const step1 = (hi1 - lo1) > 60 ? 20 : 10;

    let s1 = `<svg viewBox="0 0 ${{W}} ${{H1}}" style="width:100%;max-width:1080px;background:#ffffff;border-radius:6px;border:1px solid #e5e7eb">`;
    const slotW = Math.max(4, plotW / Math.max(1, pts.length - 1));
    hist.forEach((p, i) => {{
      if (p[3] === 1) {{
        s1 += `<rect x="${{(xPos(i)-slotW/2).toFixed(1)}}" y="${{padT}}" width="${{slotW.toFixed(1)}}" height="${{pH1}}" fill="#fef2f2"/>`;
      }}
    }});
    for (let gv = lo1; gv <= hi1; gv += step1) {{
      const yy = y1(gv);
      const is100 = gv === 100;
      s1 += `<line x1="${{padL}}" y1="${{yy.toFixed(1)}}" x2="${{W-padR}}" y2="${{yy.toFixed(1)}}" stroke="${{is100 ? '#6b7280' : '#e5e7eb'}}" stroke-width="${{is100 ? 1.2 : 1}}" stroke-dasharray="${{is100 ? '4,3' : 'none'}}"/>`;
      s1 += `<text x="${{padL-6}}" y="${{(yy+4).toFixed(1)}}" fill="${{is100 ? '#111827' : '#6b7280'}}" font-size="10" font-weight="${{is100 ? '700' : '400'}}" text-anchor="end">${{gv}}</text>`;
    }}
    const polyIpi = [];
    let lastIdx = -1;
    hist.forEach((p, i) => {{
      if (p[4] !== null && p[4] !== undefined) {{
        polyIpi.push(`${{xPos(i).toFixed(1)}},${{y1(p[4]).toFixed(1)}}`);
        lastIdx = i;
      }}
    }});
    s1 += `<polyline fill="none" stroke="#1f2937" stroke-width="2.2" points="${{polyIpi.join(' ')}}"/>`;
    if (lastIdx >= 0) {{
      const lastP = hist[lastIdx];
      const dotCol = lastP[3] === 1 ? '#9e2a2b' : '#3d8b5b';
      s1 += `<circle cx="${{xPos(lastIdx).toFixed(1)}}" cy="${{y1(lastP[4]).toFixed(1)}}" r="4.5" fill="${{dotCol}}" stroke="#ffffff" stroke-width="1.8"/>`;
      s1 += `<text x="${{padL+8}}" y="17" fill="#111827" font-size="11" font-weight="700">Indeks produkcji IPI (ostatni odczyt ${{lastP[0]}}: ${{lastP[4].toFixed(1)}} pkt)</text>`;
    }}
    s1 += `<text x="${{padL+395}}" y="17" fill="#6b7280" font-size="11">-- Baza 2021 = 100</text>`;
    s1 += `<text x="${{padL+525}}" y="17" fill="#9e2a2b" font-size="11">Jasnoczerwone tło: miesiące spadku r/r (Y=1)</text>`;
    pts.forEach((p, i) => {{
      if (p[0].endsWith('-01') || i === pts.length - 1) {{
        s1 += `<text x="${{xPos(i).toFixed(1)}}" y="${{H1-11}}" fill="#6b7280" font-size="10" text-anchor="middle">${{p[0]}}</text>`;
      }}
    }});
    s1 += '</svg>';
    ipiBox.innerHTML = s1;
  }} else {{
    ipiBox.innerHTML = '<p style="color:#6b7280;font-size:12px">Brak danych o poziomie IPI dla wybranej pary.</p>';
  }}

  // Wykres 2: Prawdopodobieństwo spadku produkcji r/r wg modeli (0-100%)
  const H = 275;
  const plotH = H - padT - padB;
  const yPos = v => padT + (1 - v / 100) * plotH;

  let svg = `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;max-width:1080px;background:#ffffff;border-radius:6px;border:1px solid #e5e7eb">`;
  svg += `<rect x="${{padL}}" y="${{yPos(100)}}" width="${{plotW}}" height="${{yPos(65)-yPos(100)}}" fill="#fef2f2"/>`;
  svg += `<rect x="${{padL}}" y="${{yPos(65)}}" width="${{plotW}}" height="${{yPos(35)-yPos(65)}}" fill="#fffbeb"/>`;
  svg += `<rect x="${{padL}}" y="${{yPos(35)}}" width="${{plotW}}" height="${{yPos(0)-yPos(35)}}" fill="#f0fdf4"/>`;
  [0, 20, 35, 50, 65, 80, 100].forEach(gv => {{
    const yy = yPos(gv);
    svg += `<line x1="${{padL}}" y1="${{yy.toFixed(1)}}" x2="${{W-padR}}" y2="${{yy.toFixed(1)}}" stroke="#e5e7eb" stroke-dasharray="${{gv===50?'4,4':'none'}}"/>`;
    svg += `<text x="${{padL-6}}" y="${{(yy+4).toFixed(1)}}" fill="#6b7280" font-size="10" text-anchor="end">${{gv}}%</text>`;
  }});
  pts.forEach((p, i) => {{
    if (p[3] === 1) {{
      svg += `<rect x="${{xPos(i)-3}}" y="${{yPos(7)}}" width="6" height="${{yPos(0)-yPos(7)}}" fill="#d96b6b" opacity="0.65" rx="1"/>`;
    }}
  }});
  const polyA = pts.map((p, i) => `${{xPos(i).toFixed(1)}},${{yPos(p[2]).toFixed(1)}}`).join(' ');
  const polyB = pts.map((p, i) => `${{xPos(i).toFixed(1)}},${{yPos(p[1]).toFixed(1)}}`).join(' ');
  svg += `<polyline fill="none" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="4,3" points="${{polyA}}"/>`;
  svg += `<polyline fill="none" stroke="#9e2a2b" stroke-width="2.4" points="${{polyB}}"/>`;
  const lastI = pts.length - 1;
  const endStyle = riskStyle(pts[lastI][1]);
  svg += `<circle cx="${{xPos(lastI)}}" cy="${{yPos(pts[lastI][1])}}" r="5.5" fill="${{endStyle.bg}}" stroke="#111827" stroke-width="1.6"/>`;
  pts.forEach((p, i) => {{
    if (p[0].endsWith('-01') || i === lastI) {{
      svg += `<text x="${{xPos(i)}}" y="${{H-11}}" fill="#6b7280" font-size="10" text-anchor="middle">${{p[0]}}</text>`;
    }}
  }});
  svg += `<text x="${{padL+8}}" y="17" fill="#9e2a2b" font-size="11" font-weight="700">- Model B (IPI+PPI+BCS)</text>`;
  svg += `<text x="${{padL+185}}" y="17" fill="#6b7280" font-size="11">-- Model A (IPI)</text>`;
  svg += `<text x="${{padL+305}}" y="17" fill="#9e2a2b" font-size="11">Słupki u dołu: rzeczywisty spadek Y=1</text>`;
  svg += `<text x="${{padL+535}}" y="17" fill="#111827" font-size="11" font-weight="600">Punkt końcowy: prognoza ${{rec.date}}</text>`;
  svg += '</svg>';
  document.getElementById('svg-timeline').innerHTML = svg;

  const recent = pts.slice(-18).reverse();
  let hh = '<thead><tr><th>Miesiąc</th><th>Poziom IPI (2021=100)</th><th>Model B (%)</th><th>Model A (%)</th><th>Rzeczywisty wynik IPI</th></tr></thead><tbody>';
  recent.forEach(p => {{
    const ipiTxt = (p[4] === null || p[4] === undefined) ? '-' : p[4].toFixed(1);
    const actual = p[3] === null ? '<span style="color:#4b5563;font-weight:600">Oczekuje na publikację Eurostatu</span>' : (p[3] === 1 ? '<span style="color:#9e2a2b;font-weight:700">Spadek r/r (Y = 1)</span>' : '<span style="color:#2d6a4f;font-weight:600">Wzrost / brak spadku (Y = 0)</span>');
    hh += `<tr><td><b>${{p[0]}}</b></td><td>${{ipiTxt}}</td><td>${{pillHtml(p[1])}}</td><td>${{p[2].toFixed(1)}}%</td><td>${{actual}}</td></tr>`;
  }});
  document.getElementById('tbl-drill-hist').innerHTML = hh + '</tbody>';
}}
populateSectors('PL', 'C29');

(function renderModelTab() {{
  const s0 = DATA.summary.nowcast_h0;
  document.getElementById('kpi-models').innerHTML = `
    <div class="kpi"><div class="lbl">Test LRT: Model B vs A (h=0)</div><div class="val">${{s0.lrt_full_vs_a.toFixed(1)}}</div><div class="sub">p &lt; 10⁻¹⁰⁰ (istotna poprawa dopasowania)</div></div>
    <div class="kpi"><div class="lbl">Bootstrap 12-letni: B &gt; A (h=0)</div><div class="val">${{s0.boot_wf12_b_vs_a.prob_b_beats_a_auc_pct}}%</div><div class="sub">&Delta;AUC = +${{s0.boot_wf12_b_vs_a.delta_auc_mean.toFixed(4)}} | &Delta;Brier = ${{s0.boot_wf12_b_vs_a.delta_brier_mean.toFixed(4)}}</div></div>
    <div class="kpi"><div class="lbl">Kalibracja ECE (12 lat, h=0)</div><div class="val">${{s0.ece_wf12_calibrated_pp.toFixed(2)}} pp</div><div class="sub">Test 2025+: ${{s0.ece_test_calibrated_pp.toFixed(2)}} pp (surowy: ${{s0.ece_test_raw_pp.toFixed(2)}} pp)</div></div>
    <div class="kpi"><div class="lbl">Maksymalny VIF (Model B pełny)</div><div class="val">${{s0.max_vif_model_b_full.toFixed(2)}}</div><div class="sub">Brak współliniowości (próg &lt; 5)</div></div>
  `;

  let ct = '<thead><tr><th>Horyzont</th><th>Model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>Spec.</th><th>F1</th><th>ROC-AUC</th><th>PR-AUC</th><th>LogLoss</th><th>Brier</th><th>ECE (pp)</th></tr></thead><tbody>';
  DATA.test_comp.forEach(r => {{
    const cls = r.model === 'Model_B_Full' ? ' class="row-highlight"' : '';
    ct += `<tr${{cls}}>
      <td>${{r.horizon}}</td><td>${{r.model}}</td><td>${{r.accuracy_pct.toFixed(2)}}%</td>
      <td>${{r.precision_pct.toFixed(2)}}%</td><td>${{r.recall_pct.toFixed(2)}}%</td>
      <td>${{r.specificity_pct.toFixed(2)}}%</td><td>${{r.f1_pct.toFixed(2)}}%</td>
      <td><b>${{r.roc_auc.toFixed(4)}}</b></td><td>${{r.pr_auc.toFixed(4)}}</td>
      <td>${{r.log_loss.toFixed(4)}}</td><td>${{r.brier_score.toFixed(4)}}</td><td>${{r.ece_pp.toFixed(2)}}</td>
    </tr>`;
  }});
  document.getElementById('tbl-test-comp').innerHTML = ct + '</tbody>';

  let cf = '<thead><tr><th>Zmienna</th><th>VIF</th><th>&beta; (std)</th><th>z-stat</th><th>OR (+1 SD)</th><th>95% CI</th></tr></thead><tbody>';
  DATA.coef_h0.forEach(r => {{
    cf += `<tr>
      <td><b>${{r.variable}}</b><br><span style="color:#6b7280;font-size:11px">${{r.label_pl}}</span></td>
      <td>${{r.vif_train === null ? '-' : r.vif_train.toFixed(2)}}</td>
      <td>${{r.beta_std.toFixed(3)}}</td>
      <td>${{r.z_stat.toFixed(1)}}</td>
      <td><b>${{r.odds_ratio_1sd.toFixed(3)}}</b></td>
      <td>[${{r.or_1sd_ci95_lo.toFixed(3)}}, ${{r.or_1sd_ci95_hi.toFixed(3)}}]</td>
    </tr>`;
  }});
  document.getElementById('tbl-coefs').innerHTML = cf + '</tbody>';

  let cm = '<thead><tr><th>Państwo</th><th>Test n</th><th>Model A AUC</th><th>Model B AUC</th><th>Trafność B</th><th>Brier B</th></tr></thead><tbody>';
  DATA.country_metrics.forEach(r => {{
    cm += `<tr>
      <td><b>${{r.country}}</b> - ${{r.country_name_pl}}</td>
      <td>${{r.test_obs}}</td>
      <td>${{r.model_a_roc_auc.toFixed(3)}}</td>
      <td><b>${{r.model_b_roc_auc.toFixed(3)}}</b></td>
      <td>${{r.model_b_acc_pct.toFixed(1)}}%</td>
      <td>${{r.model_b_brier.toFixed(4)}}</td>
    </tr>`;
  }});
  document.getElementById('tbl-ctry-auc').innerHTML = cm + '</tbody>';
}})();
</script>
</body>
</html>
"""
    OUT_REPORT_HTML.write_text(html, encoding="utf-8")
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PAGES_HTML.write_text(html, encoding="utf-8")
    print(f"Saved {OUT_REPORT_HTML} and {OUT_PAGES_HTML} ({OUT_REPORT_HTML.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_html()
