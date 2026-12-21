# European Industrial Early Warning System (EIEWS)

System wczesnego ostrzegania przed spadkiem produkcji przemysłowej (rok do roku) w państwach Unii Europejskiej, zbudowany w oparciu o regresję logistyczną oraz oficjalne, otwarte dane **Eurostatu** (SDMX 2.1 API) i **Komisji Europejskiej (DG ECFIN)**.

Projekt zrealizowany na przedmiot **Podstawy programowania w metodach ilościowych** na kierunku **Metody Ilościowe w Ekonomii i Systemy Informacyjne (MIESI)** w **Szkole Głównej Handlowej w Warszawie**. Całość korzysta wyłącznie z bezpłatnych, publicznych źródeł danych oraz odtwarzalnego pipeline'u w Pythonie, R, SQL i GitHub Actions.

---

## Główne wyniki (Test `2025-2026` i 12-letni Walk-Forward `2015-2026`)

| Horyzont | Model | Trafność (`2025-26`) | Recall (`2025-26`) | ROC-AUC (`2025-26`) | Brier (`2025-26`) | 12-letni ROC-AUC (`2015-26`) |
|---|---|---:|---:|---:|---:|---:|
| **Nowcasting `h=0`** (~30 dni przed IPI) | Benchmark naiwny | 68,99% | 68,83% | 0,6899 | 0,2174 | 0,7106 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model A** (tylko IPI) | 79,93% | 83,85% | 0,8692 | 0,1487 | 0,8933 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model B Core** (+ PPI + ICI) | 79,78% | 83,57% | **0,8709** | **0,1474** | 0,8954 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model B Full** (+ PPI + Q5 + Q2) | 79,55% | 83,47% | **0,8706** | **0,1476** | **0,8956** |
| **Forecasting `h=1`** (~45 dni przed IPI) | Benchmark naiwny | 66,89% | 66,97% | 0,6689 | 0,2240 | 0,6771 |
| **Forecasting `h=1`** (~45 dni przed IPI) | **Model A** (tylko IPI) | 77,01% | 83,24% | 0,8523 | 0,1600 | 0,8661 |
| **Forecasting `h=1`** (~45 dni przed IPI) | **Model B Full** (+ PPI + Q5 + Q2) | **77,11%** | 82,76% | **0,8539** | **0,1585** | **0,8698** |

- **Zakres panelu:** **18 państw UE x wszystkie 24 działy przetwórstwa NACE Rev. 2 (`C10-C33`) = 370 kompletnych par** (próg co najmniej 80% kompletności, bez imputacji), okres **`2005-01` do `2026-10`** (**95 233 obserwacje**).
- **Weryfikacja hipotezy badawczej:** Dodanie dynamiki cen producentów (`ppi_yoy`, OR = `1,086`) oraz podsektorowych ankiet koniunktury (`production_expectations`, OR = `0,785`; `order_books`, OR = `0,849`) istotnie poprawia dopasowanie i jakość prognoz względem Modelu A (**LRT = `775,2`** w `h=0` i **`972,5`** w `h=1`, $p < 10^{-100}$; 100% zwycięstw w 12-letnim bootstrapie klastrowanym po miesiącach), przy niskiej współliniowości (maks. **VIF = `1,64`**).
- **Bieżące prognozy (`2026-11`, aktualizacja `2026-12-16`):** Średnie ryzyko w UE-18 wynosi **49,8%** (najwyższe: Rumunia `68,0%`, Portugalia `67,0%`, Niemcy `66,6%`; najniższe: **Polska `19,9%`**, Dania `30,3%`).

---

## Podgląd wizualizacji

| Bieżące alerty (`live_alerts_latest`) | Ewaluacja modeli (`2015-2026`) |
|---|---|
| ![Bieżące alerty](reports/figures/live_alerts_latest_heatmap.png) | ![Ewaluacja modeli](reports/figures/final_model_evaluation.png) |

---

## Struktura projektu

```text
├── app/
│   └── dashboard.py                 # Aplikacja Streamlit (lokalna lub Streamlit Cloud)
├── docs/
│   ├── index.html                   # Interaktywny dashboard publikowany przez GitHub Pages
│   ├── FINAL_REPORT.md              # Raport końcowy z wynikami modelowania
│   ├── DATA_AVAILABILITY_REPORT.md  # Raport audytu dostępności danych (27 państw x 24 działy)
│   ├── DATA_SOURCES.md              # Dokumentacja API Eurostatu, DG ECFIN i licencji CC BY 4.0
│   ├── DATA_DICTIONARY.md           # Słownik zmiennych, mapowanie kodów i flag jakościowych
│   └── METHODOLOGY.md               # Metodologia, ochrona przed data leakage i ograniczenia
├── R/
│   └── logistic_models.R            # Równoległa implementacja w R (glm, LRT, DeLong, vcovCL)
├── reports/
│   ├── dashboard.html               # Lokalna kopia interaktywnego dashboardu HTML
│   ├── live_forecasts_latest.csv    # Najnowsze prognozy ryzyka (0-100%)
│   ├── historical_predictions_recent.csv # Historia prognoz out-of-sample od 2020 r.
│   ├── final_*.csv                  # Zestawienia metryk, OR, VIF, kalibracji, państw i branż
│   ├── matrices/                    # Macierze dostępności 27x24
│   └── figures/                     # Wykresy (audyt, EDA, ewaluacja modeli, bieżące alerty)
├── scripts/
│   ├── audit_data_availability.py   # Pobieranie danych z API i audyt kompletności
│   ├── build_dataset.py             # Budowa paneli bez data leakage (h=0, h=1, live)
│   ├── run_eda.py                   # Eksploracja danych, korelacje i reżimy makroekonomiczne
│   ├── run_backtest.py              # Silnik estymacji (IRLS MLE, bootstrap, walk-forward)
│   ├── train_and_evaluate.py        # Estymacja modeli, kalibracja Platta i prognozy live
│   └── build_dashboard_html.py      # Generator dashboardu HTML (reports/dashboard.html i docs/index.html)
├── sql/
│   ├── schema.sql                   # Schemat PostgreSQL ze słownikami i tabelą migawek historycznych
│   └── queries.sql                  # Zestaw zapytań analitycznych SQL
├── .github/workflows/
│   └── monthly_update.yml           # Harmonogram automatycznej aktualizacji w GitHub Actions
└── requirements.txt
```

---

## Uruchomienie i odtwarzalność

### 1. Podgląd dashboardu w przeglądarce
Otwórz lokalnie plik [`reports/dashboard.html`](reports/dashboard.html) (lub udostępnij [`docs/index.html`](docs/index.html) przez GitHub Pages).

### 2. Odtworzenie pipeline'u w Pythonie
```bash
pip install -r requirements.txt

# 1. Pobranie aktualnych danych z API Eurostatu i DG ECFIN oraz audyt
python scripts/audit_data_availability.py --download

# 2. Budowa paneli modelowych (h=0, h=1, dane bieżące)
python scripts/build_dataset.py

# 3. Eksploracyjna Analiza Danych (EDA)
python scripts/run_eda.py

# 4. Trening skalibrowanych modeli, ewaluacja i prognozy bieżące
python scripts/train_and_evaluate.py

# 5. Wygenerowanie dashboardu HTML
python scripts/build_dashboard_html.py
```

### 3. Weryfikacja w języku R (R / RStudio)
```bash
Rscript R/logistic_models.R
```

### 4. Uruchomienie aplikacji Streamlit (opcjonalnie)
```bash
streamlit run app/dashboard.py
```

---

## Źródła danych i licencja

- **Dane statystyczne:**  
  *Source: Eurostat (`sts_inpr_m`, `sts_inpp_m`, `sts_inppd_m`, `sts_inppnd_m`, `ei_bsin_m_r2`) and European Commission, Directorate-General for Economic and Financial Affairs (DG ECFIN, Business and Consumer Surveys, Industry Subsectors NACE Rev. 2).*  
  Dane udostępniane są na licencji **Creative Commons Attribution 4.0 International (CC BY 4.0)** (Decyzja Komisji 2011/833/UE). Przetworzenia obejmują wyznaczenie dynamik r/r i m/m, efektu bazy, wskaźników zmienności, zmiennej binarnej $Y$ oraz estymację prawdopodobieństw w modelach regresji logistycznej.
- **Kod źródłowy:** publikowany na licencji **MIT**.
