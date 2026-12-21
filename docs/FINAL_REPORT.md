# Raport końcowy: European Industrial Early Warning System

**Temat projektu:** System wczesnego ostrzegania przed spadkiem produkcji przemysłowej w państwach Unii Europejskiej z wykorzystaniem regresji logistycznej  
**Przedmiot:** Podstawy programowania w metodach ilościowych  
**Kierunek:** Metody Ilościowe w Ekonomii i Systemy Informacyjne (MIESI), Szkoła Główna Handlowa w Warszawie  
**Stan danych:** 2026-12-16 (IPI do `2026-10`, PPI i BCS do `2026-11`)  
**Dashboard:** [`reports/dashboard.html`](../reports/dashboard.html) (oraz [`docs/index.html`](index.html)) | **Aplikacja Streamlit:** [`app/dashboard.py`](../app/dashboard.py)

---

## 1. Podsumowanie wyników i odpowiedź na pytanie badawcze

**Pytanie badawcze:**  
*Czy uwzględnienie cen producentów (PPI) oraz wskaźników koniunktury przemysłowej (BCS) poprawia skuteczność przewidywania spadków produkcji przemysłowej (r/r) w państwach Unii Europejskiej względem modelu opartego wyłącznie na historycznych danych produkcyjnych (IPI)?*

**Odpowiedź empiryczna:** Tak. Poprawa jakości prognoz jest istotna statystycznie i powtarzalna w całym 12-letnim okresie testowania kroczącego (`2015-2026`), choć głównym czynnikiem wyjaśniającym pozostaje historia produkcji (efekt bazy i dynamika IPI).

Zestawienie wyników na wydzielonym zbiorze testowym **`2025-2026`** oraz w **12-letnim teście kroczącym Walk-Forward (`2015-2026`, ok. 46 tys. prognoz out-of-sample)**:

| Horyzont operacyjny | Model | Trafność Test `2025-26` | Recall Test `2025-26` | ROC-AUC Test `2025-26` | Brier Test `2025-26` | ROC-AUC 12 lat (`2015-26`) | Brier 12 lat (`2015-26`) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Nowcasting `h=0`** (~30 dni przed IPI) | Benchmark naiwny | 68,99% | 68,83% | 0,6899 | 0,2174 | 0,7106 | 0,1987 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model A** (tylko IPI) | 79,93% | 83,85% | 0,8692 | 0,1487 | 0,8933 | 0,1309 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model B Core** (+ `ppi_yoy` + `ICI`) | 79,78% | 83,57% | **0,8709** | **0,1474** | 0,8954 | 0,1294 |
| **Nowcasting `h=0`** (~30 dni przed IPI) | **Model B Full** (+ PPI + `Q5` + `Q2`) | 79,55% | 83,47% | **0,8706** | **0,1476** | **0,8956** | **0,1293** |
| **Forecasting `h=1`** (~45 dni przed IPI) | Benchmark naiwny | 66,89% | 66,97% | 0,6689 | 0,2240 | 0,6771 | 0,2119 |
| **Forecasting `h=1`** (~45 dni przed IPI) | **Model A** (tylko IPI) | 77,01% | 83,24% | 0,8523 | 0,1600 | 0,8661 | 0,1476 |
| **Forecasting `h=1`** (~45 dni przed IPI) | **Model B Full** (+ PPI + `Q5` + `Q2`) | **77,11%** | 82,76% | **0,8539** | **0,1585** | **0,8698** | **0,1453** |

- **Istotność statystyczna różnicy między Modelem B a Modelem A:**
  - **Test ilorazu wiarygodności (LRT na próbie treningowej):** `LR = 775,19` w `h=0` oraz `LR = 972,51` w `h=1` ($p < 10^{-100}$).
  - **Bootstrap parowany klastrowany po miesiącach (500 powtórzeń):** w 12-letnim teście Walk-Forward (`142` miesiące) Model B przewyższa Model A w **100,0% losowań** zarówno w `h=0` ($\Delta\text{AUC} = +0{,}0022$, 95% CI `[+0,0012; +0,0035]`; $\Delta\text{Brier} = -0{,}0016$), jak i w `h=1` ($\Delta\text{AUC} = +0{,}0037$, 95% CI `[+0,0021; +0,0054]`; $\Delta\text{Brier} = -0{,}0023$). Na 22-miesięcznym zbiorze testowym `2025-2026` Model B wygrywa w **95,6%** prób (`h=0`, $\Delta\text{Brier} = -0{,}0010$, 95% CI `[-0,0018; -0,0002]`) i **92,6%** prób (`h=1`, $\Delta\text{Brier} = -0{,}0014$, 95% CI `[-0,0026; -0,0003]`).
  - **Porównanie z benchmarkiem naiwnym:** Model B wygrywa w **100,0%** prób bootstrapu, podnosząc ROC-AUC o **+0,181** (`h=0`) oraz **+0,184** (`h=1`), a trafność klasyfikacji o **+10 do +11 punktów procentowych**.
- **Zastosowanie bieżące:** Na dzień `2026-12-16` wyznaczono prognozy na **listopad 2026 (`2026-11`)**, czyli ok. 30 dni przed publikacją oficjalnego indeksu IPI Eurostatu. Średnie prawdopodobieństwo spadku w UE-18 wynosi **49,8%**, przy wyraźnym zróżnicowaniu między krajami: najwyższe w **Rumunii (`68,0%`), Portugalii (`67,0%`) i Niemczech (`66,6%`)**, a najniższe w **Polsce (`19,9%`)** i **Danii (`30,3%`)**.

---

## 2. Zakres danych i konfiguracja panelu

Szczegółowy audyt dostępności danych dla 27 państw UE i 24 działów NACE (`C10-C33`) znajduje się w [`docs/DATA_AVAILABILITY_REPORT.md`](DATA_AVAILABILITY_REPORT.md) oraz [`docs/DATA_SOURCES.md`](DATA_SOURCES.md). Na podstawie audytu przyjęto poniższą konfigurację panelu bez imputacji braków:

- **Źródła danych (publiczne API, licencja CC BY 4.0):**
  1. Eurostat `sts_inpr_m` (IPI, rok bazowy `I21`, wariant `CA` dla zmiennej celu $Y$ i dynamiki r/r z `99,9988%` zgodności z oficjalnym `PCH_SM`; wariant `SCA` dla dynamiki m/m, trendu i zmienności).
  2. Eurostat `sts_inpp_m` (PPI ogółem, `NSA`, `I21`, kompletność `72,51%` i spójność z całkowitym wolumenem produkcji krajowej i eksportowej).
  3. Komisja Europejska (DG ECFIN) `industry_subsectors_sa_nace2.zip` (miesięczne badania koniunktury dla wszystkich 24 działów NACE `C10-C33`, kompletność `89,3%-89,6%`).
  4. Eurostat `ei_bsin_m_r2` (krajowy BCS `99,85%`, stosowany wyłącznie jako osobny wariant kontrolny poziomu makro).
- **Zakres geograficzny (18 państw UE):** `AT, BE, BG, CZ, DK, FI, FR, EL, ES, NL, LT, DE, PL, PT, RO, SE, HU, IT`.  
  *Przyczyny wykluczeń:* 7 mniejszych państw (`CY, EE, HR, LU, MT, SI, SK`) korzysta z uproszczeń raportowania w rozporządzeniu EBS (UE) 2019/2152 (brak 2-cyfrowego IPI w Eurostacie); Łotwa (`LV`) nie raportuje 2-cyfrowego PPI; Irlandia (`IE`) ma 19 z 24 działów objętych tajemnicą statystyczną (`@C`) w IPI oraz wstrzymane podsektorowe BCS po `2023-01`.
- **Zakres sektorowy:** **wszystkie 24 działy NACE (`C10-C33`)** w niezbilansowanym panelu obejmującym **370 par państwo-sektor** o kompletności co najmniej 80% (85,6% siatki 18x24; pozostałe 62 pary wynikają głównie z tajemnicy statystycznej `@C` i nie są uzupełniane).
- **Zakres czasowy i podział chronologiczny (`2005-01` do `2026-10`, bufor opóźnień od `2003-11`):**
  - Łącznie **95 233 obserwacje** (`h=0`; `h=1`: **95 117**). Włączenie lat `2005-2009` (w tym kryzysu `2008-2009`) poprawiło ROC-AUC na zbiorze testowym `2025-2026` względem wariantu startującego od `2010` (`0,8724` vs `0,8701` w backteście).
  - **Trening:** `2005-01` do `2022-12` (**78 403 obs.**) | **Walidacja:** `2023-01` do `2024-12` (**8 838 obs.**) | **Test:** `2025-01` do `2026-10` (**7 992 obs.**).

---

## 3. Eksploracyjna Analiza Danych (EDA) i cykle koniunkturalne

Szczegółowe tabele zapisano w [`reports/eda_summary_stats.csv`](../reports/eda_summary_stats.csv), [`reports/eda_correlations.csv`](../reports/eda_correlations.csv) i [`reports/eda_crisis_comparison.csv`](../reports/eda_crisis_comparison.csv), a wykresy w [`eda_macro_regimes_timeline.png`](../reports/figures/eda_macro_regimes_timeline.png), [`eda_correlation_matrix.png`](../reports/figures/eda_correlation_matrix.png) oraz [`eda_feature_distributions_by_y.png`](../reports/figures/eda_feature_distributions_by_y.png).

### 3.1. Zdolność separacji pojedynczych zmiennych (`Y = 0` vs `Y = 1`)
- **Cechy produkcyjne (IPI):**
  - `ipi_carryover_pct` (efekt bazy $t-1$ vs $t-12$): średnia **`+8,84%`** przy wzroście vs **`-7,12%`** przy spadku (Cohen's $d = -1{,}011$, $r = -0{,}441$).
  - `ipi_yoy`: `+7,90%` vs `-5,58%` ($d = -0{,}761$).
  - `ipi_trend_3m_6m_pct`: `+0,86%` vs `-0,90%` ($d = -0{,}480$).
- **Cechy koniunkturalne (BCS):**
  - Podsektorowy `industry_confidence` (`COF`): `-1,67 pp` vs **`-10,11 pp`** ($d = -0{,}532$, wyższa separacja niż dla krajowego `country_industry_confidence`: $d = -0{,}504$).
  - `order_books` (`Q2`): `-13,56 pp` vs **`-25,79 pp`** ($d = -0{,}454$).
  - `production_expectations` (`Q5`): `+11,98 pp` vs **`+1,65 pp`** ($d = -0{,}443$).

### 3.2. Rozkład spadków w okresach makroekonomicznych (`2005-2026`)

| Okres makroekonomiczny | Liczba obs. | Udział spadków `Y=1` | Mediana IPI r/r | Mediana PPI r/r | Średnie ICI (pp) | Średnie Q2 zamówienia |
|---|---:|---:|---:|---:|---:|---:|
| `2005-2007` (wzrost przedkryzysowy) | 12 157 | 31,17% | +4,05% | +2,05% | +0,76 | -9,62 |
| `2008-2009` (Globalny Kryzys Finansowy) | 8 708 | **70,95%** | **-6,82%** | +1,54% | **-15,27** | **-34,93** |
| `2010-2013` (kryzys strefy euro) | 17 708 | 45,58% | +0,85% | +1,33% | -8,58 | -27,35 |
| `2014-2019` (stabilny wzrost UE) | 26 640 | 37,54% | +2,18% | +0,71% | -1,95 | -12,23 |
| `2020-2021` (szok COVID-19 i odbicie) | 8 781 | 46,44% | +0,57% | +0,94% | -5,66 | -19,31 |
| `2022-2024` (szok energetyczny / spowolnienie) | 13 247 | **52,05%** | -0,35% | **+4,21%** | -6,63 | -17,80 |
| `2025-2026` (zbiór testowy out-of-sample) | 7 992 | 48,89% | 0,00% | +1,36% | -7,02 | -22,50 |

---

## 4. Inżynieria cech, redukcja współliniowości (VIF) i brak wycieku danych

Wstępna diagnostyka surowych poziomów indeksów (`ipi_lag_1`, `ipi_lag_3`, `ipi_lag_12`, `ipi_avg_3m`, `ipi_avg_6m`) wykazała bardzo silną współliniowość (**`VIF = 523,2`** dla `ipi_avg_3m` oraz `164,6` dla `ipi_lag_1`), a także współliniowość między agregatem `industry_confidence` (`VIF = 7,17`) a jego liniowymi składowymi `Q2` i `Q5`.

W ostatecznej specyfikacji poziomy indeksów zastąpiono **bezwymiarowymi relacjami procentowymi**, a w Modelu B Full wskaźnik `COF` rozbito na niezależne składowe `production_expectations` (`Q5`), `order_books` (`Q2`) oraz zmianę `industry_confidence_change`:
- **Diagnostyka VIF:** Maksymalna wartość spadła z `523,2` do **`1,64`** (wszystkie zmienne ciągłe mieszczą się w przedziale `1,08-1,64`).
- **Efekt bazy w trybie Forecasting (`h=1`):** Indeks bazowy sprzed 12 miesięcy (`IPI(t-12)`) jest opublikowany na 10 miesięcy przed momentem prognozy `t-1`. Uwzględnienie w pełni dostępnego efektu bazy `ipi_carryover_pct = (IPI(t-2)/IPI(t-12) - 1) * 100` podniosło ROC-AUC prognozy z 1-miesięcznym wyprzedzeniem z `0,748` do **`0,854`** na teście `2025-2026` oraz **`0,870`** w 12-letnim Walk-Forward, bez naruszenia dyscypliny czasowej.

---

## 5. Wyniki estymacji i ilorazy szans (Odds Ratios)

Tabela przedstawia współczynniki standaryzowane ($\beta_{\text{std}}$ na `+1 SD` zmiennej), VIF, statystyki $z$, $p$-value oraz ilorazy szans (**Odds Ratios**) dla **Modelu B pełnego (`nowcast_h0`, z efektami stałymi 18 państw, 24 branż i 12 miesięcy; $n = 78\,403$)**. Wykres: [`reports/figures/final_odds_ratios.png`](../reports/figures/final_odds_ratios.png), pełne zestawienie: [`reports/final_coefficients_and_odds_ratios.csv`](../reports/final_coefficients_and_odds_ratios.csv).

| Zmienna | Opis | VIF | $\beta_{\text{std}}$ | $z$-stat | $p$-value | OR (+1 SD) | 95% CI dla OR | Interpretacja ekonomiczna |
|---|---|---:|---:|---:|---:|---:|---|---|
| `ipi_carryover_pct` | Efekt bazy IPI ($t-1$ vs $t-12$, %) | 1,64 | -5,324 | -106,26 | < 10⁻³⁰⁰ | **0,005** | [0,004; 0,005] | Główny predyktor: wyższa bieżąca produkcja względem bazy sprzed roku wyraźnie obniża szanse spadku r/r. |
| `ipi_mom` | Dynamika IPI m/m (%) | 1,14 | +1,104 | +51,40 | < 10⁻³⁰⁰ | **3,017** | [2,892; 3,146] | Powrót do średniej (mean reversion): przy ustalonym efekcie bazy gwałtowny skok w $t-1$ zwiększa szanse korekty w $t$. |
| `ipi_yoy` | Ostatnia dynamika IPI r/r (%) | 1,63 | +0,420 | +13,30 | 2,3×10⁻⁴⁰ | **1,522** | [1,430; 1,619] | Koryguje różnicę między bazą $t-13$ a $t-12$ przy kontrolowanym `ipi_carryover_pct`. |
| `ipi_trend_3m_6m_pct` | Trend krótkoterminowy 3m vs 6m (%) | 1,23 | +0,339 | +20,23 | 5,2×10⁻⁹¹ | **1,404** | [1,358; 1,451] | Efekt korekty krótkookresowej po kontroli efektu bazy. |
| `ipi_cv_6m_pct` | Zmienność IPI 6m (CV %) | 1,08 | -0,151 | -8,18 | 2,8×10⁻¹⁶ | **0,860** | [0,830; 0,892] | Niewielki efekt stabilizujący w branżach o większej zmienności. |
| `ppi_yoy` | **Ceny producentów PPI r/r (%)** | 1,14 | **+0,082** | **+6,52** | **7,0×10⁻¹¹** | **1,086** | **[1,059; 1,113]** | Presja kosztowa: wzrost rocznej inflacji PPI o +1 SD zwiększa szanse spadku wolumenu o **+8,6%**. |
| `ppi_mom` | Ceny producentów PPI m/m (%) | 1,12 | -0,013 | -0,99 | 0,320 | 0,987 | [0,961; 1,013] | Nieistotna statystycznie przy kontroli rocznego `ppi_yoy`. |
| `production_expectations` | **Oczekiwania produkcji Q5 (pp)** | 1,31 | **-0,242** | **-17,93** | **6,8×10⁻⁷²** | **0,785** | **[0,765; 0,806]** | Najsilniejszy sygnał ankietowy: wzrost oczekiwań o +1 SD obniża szanse spadku produkcji o **-21,5%**. |
| `order_books` | **Portfel zamówień Q2 (pp)** | 1,27 | **-0,164** | **-12,19** | **3,5×10⁻³⁴** | **0,849** | **[0,826; 0,871]** | Lepsza ocena portfela zamówień o +1 SD obniża szanse spadku produkcji o **-15,1%**. |
| `industry_confidence_change` | Zmiana ICI m/m (pp) | 1,14 | +0,013 | +1,12 | 0,264 | 1,013 | [0,990; 1,037] | Nieistotna statystycznie przy jednoczesnym uwzględnieniu poziomów `Q5` i `Q2`. |

> **Wniosek:** Spośród dodatkowych wskaźników statystycznie istotne są **`production_expectations` (`Q5`, OR = 0,785)**, **`order_books` (`Q2`, OR = 0,849)** oraz **`ppi_yoy` (OR = 1,086)**. Zmienne różnicowe `ppi_mom` i `industry_confidence_change` nie wnoszą dodatkowej informacji ponad poziomy, dlatego oszczędny **Model B Core** osiąga niemal identyczne wyniki co **Model B Full**.

---

## 6. Ewaluacja modeli (11 metryk, kalibracja, kraje i sektory)

Kompletne wyniki znajdują się w [`reports/final_model_comparison.csv`](../reports/final_model_comparison.csv), [`reports/final_calibration_table.csv`](../reports/final_calibration_table.csv) oraz na wykresach [`final_model_evaluation.png`](../reports/figures/final_model_evaluation.png) i [`final_confusion_matrices.png`](../reports/figures/final_confusion_matrices.png).

### 6.1. Zbiór testowy `2025-2026` (kalibracja Platta na `2023-2024`, próg 50%)

| Horyzont | Model | Accuracy | Precision | Recall | Specificity | F1 | ROC-AUC | PR-AUC | Log Loss | Brier | ECE (pp) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `h=0` | Benchmark naiwny | 68,99% | 68,09% | 68,83% | 69,16% | 68,46% | 0,6899 | 0,6211 | 0,6284 | 0,2174 | 5,33 |
| `h=0` | Model A (IPI) | 79,93% | 77,10% | 83,85% | 76,18% | 80,33% | 0,8692 | 0,8560 | 0,4823 | 0,1487 | 5,62 |
| `h=0` | **Model B Core (PPI + ICI)** | 79,78% | 77,02% | 83,57% | 76,16% | 80,16% | **0,8709** | **0,8593** | **0,4772** | **0,1474** | 5,07 |
| `h=0` | **Model B Full (PPI + Q5 + Q2)** | 79,55% | 76,75% | 83,47% | 75,81% | 79,97% | 0,8706 | 0,8591 | 0,4781 | 0,1476 | 5,06 |
| `h=0` | Model B (BCS krajowy `ei_bsin`) | **80,23%** | **78,34%** | 82,31% | **78,24%** | 80,28% | 0,8691 | 0,8577 | 0,4787 | 0,1477 | 4,98 |
| `h=1` | Benchmark naiwny | 66,89% | 65,83% | 66,97% | 66,81% | 66,40% | 0,6689 | 0,6022 | 0,6414 | 0,2240 | 4,25 |
| `h=1` | Model A (IPI) | 77,01% | 73,31% | 83,24% | 71,06% | 77,96% | 0,8523 | 0,8413 | 0,5011 | 0,1600 | 5,00 |
| `h=1` | **Model B Core (PPI + ICI)** | 76,80% | 73,43% | 82,27% | 71,58% | 77,60% | **0,8541** | **0,8444** | **0,4961** | **0,1584** | 4,83 |
| `h=1` | **Model B Full (PPI + Q5 + Q2)** | 77,11% | 73,64% | 82,76% | 71,72% | 77,93% | 0,8539 | 0,8443 | 0,4963 | 0,1585 | 4,79 |
| `h=1` | Model B (BCS krajowy `ei_bsin`) | **77,25%** | **74,51%** | 81,19% | **73,48%** | 77,71% | 0,8532 | 0,8441 | 0,4946 | 0,1578 | **3,88** |

### 6.2. Wnioski z ewaluacji
1. **Kalibracja i zmiana reżimu:** W 12-letnim teście kroczącym (`2015-2026`, ok. 46 tys. obserwacji) krocząca kalibracja Platta utrzymuje niski błąd kalibracji: **`ECE = 3,51 pp`** (`h=0`) oraz **`3,32 pp`** (`h=1`). Na zbiorze `2025-2026` niewielkie przesunięcie w górę (`ECE = 5,06 pp`) wynika z różnicy udziału spadków między latami walidacyjnymi `2023-2024` (`58%`) a okresem `2025-2026` (`48,9%`), czyli typowego przesunięcia rozkładu bazowego (*prior shift*).
2. **Podsektorowy a krajowy BCS:** W obu horyzontach ankiety podsektorowe DG ECFIN uzyskują wyższy ROC-AUC i PR-AUC na zbiorze testowym `2025-2026` (`0,8709` vs `0,8691` w `h=0`; `0,8541` vs `0,8532` w `h=1`). W długim okresie 12 lat agregat krajowy (`ei_bsin_m_r2`) osiąga porównywalne wyniki (`0,8964` vs `0,8956` w `h=0`) ze względu na niższy szum próbkowania w mniejszych działach. W dalszym rozwoju projektu warto przetestować jednoczesne uwzględnienie koniunktury krajowej oraz odchylenia branży od średniej krajowej.
3. **Skuteczność według państw i sektorów:** Wyniki w [`reports/final_country_metrics.csv`](../reports/final_country_metrics.csv) i [`reports/final_sector_metrics.csv`](../reports/final_sector_metrics.csv) pokazują stabilność jakości w całej UE-18: wszystkie 18 państw przekracza ROC-AUC = `0,80` (od Portugalii `0,805`, przez Polskę ok. `0,85` i Niemcy ok. `0,86`, po Finlandię ok. `0,92`), a 23 z 24 branż przekraczają `0,83`.

---

## 7. Bieżące alerty wczesnego ostrzegania (`2026-11`)

Na pełnej historii `2005-01` do `2026-10` wyestymowano modele produkcyjne i policzono bieżące prawdopodobieństwa spadku dla **362 par państwo-sektor na listopad 2026** (ok. 30 dni przed komunikatem IPI Eurostatu): [`reports/live_forecasts_latest.csv`](../reports/live_forecasts_latest.csv) oraz heatmapa [`reports/figures/live_alerts_latest_heatmap.png`](../reports/figures/live_alerts_latest_heatmap.png).

- **Obraz UE-18 (`2026-11`):** Średnie prawdopodobieństwo spadku produkcji wynosi **49,76%**, w tym `137` par w strefie wysokiego ryzyka (`>=65%`), `96` w strefie umiarkowanej (`35-65%`) oraz `129` w strefie niskiego ryzyka (`<35%`).
- **Państwa o najwyższym średnim ryzyku:** Rumunia (`68,0%`), Portugalia (`67,0%`), Niemcy (`66,6%`, podwyższone ryzyko m.in. w motoryzacji `C29: 93%`, maszynach `C28: 85%`, metalach `C24: 83%`, meblach `C31: 89%`), Bułgaria (`60,0%`), Hiszpania (`59,8%`), Francja (`56,5%`), Włochy (`56,4%`).
- **Państwa o najniższym średnim ryzyku:** Polska (`19,9%`, pojedyncze podwyższone odczyty w tekstyliach `C13: 99%`, odzieży `C14: 94%` i meblach `C31: 77%`), Dania (`30,3%`), Czechy (`33,8%`), Szwecja (`35,8%`).

---

## 8. Architektura techniczna, skrypt R, SQL i ograniczenia

- **Python:** pełny pipeline od pobierania danych z API (`audit_data_availability.py`), przez budowę paneli (`build_dataset.py`), analizę EDA (`run_eda.py`), estymację i kalibrację (`train_and_evaluate.py`), aż po wygenerowanie dashboardu (`build_dashboard_html.py`) działa w oparciu o lekkie biblioteki (`pandas`, `numpy`, `matplotlib`, `openpyxl`).
- **R ([`R/logistic_models.R`](../R/logistic_models.R)):** równoległa implementacja w `glm(..., family = binomial)` z tym samym kodowaniem zmiennych, standaryzacją na próbie treningowej, kalibracją Platta, testem LRT, testem DeLonga (`pROC`) oraz klastrowanymi błędami standardowymi (`sandwich::vcovCL`). Skrypt jest gotowy do uruchomienia w RStudio lub z linii poleceń (`Rscript R/logistic_models.R`).
- **PostgreSQL ([`sql/schema.sql`](../sql/schema.sql), [`sql/queries.sql`](../sql/queries.sql)) i GitHub Actions ([`monthly_update.yml`](../.github/workflows/monthly_update.yml)):** schemat obejmuje słowniki państw i sektorów oraz tabelę migawek historycznych `fact_early_warning_forecasts` (pozwalającą gromadzić przyszłe archiwum *vintages*), a harmonogram GitHub Actions odświeża dane i dashboard 2. i 17. dnia każdego miesiąca.
- **Ograniczenia metodologiczne:**
  1. Brak 2-cyfrowego IPI dla 7 mniejszych państw (wyłączenie EBS), brak 2-cyfrowego PPI dla Łotwy oraz poufność `@C` w Irlandii i wybranych działach (`C12`, `C19`).
  2. Brak archiwalnych wersji danych (*real-time vintages*) w API Eurostatu i DG ECFIN, co oznacza pracę na zrewidowanych szeregach oraz re-estymowanych co miesiąc seriach `SCA`/`SA`.
  3. Rewizje wartości tymczasowych (`p`) w ostatnich miesiącach oraz planowane przejście statystyki STS na klasyfikację **NACE Rev. 2.1 w 2028 r.**
  4. Przesunięcia rozkładu bazowego (*prior shift*) między oknem walidacyjnym (`2023-2024`) a okresem testowym (`2025-2026`), co przemawia za regularną rekalibracją w pracy bieżącej.
