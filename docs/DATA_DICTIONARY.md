# Słownik danych (Data Dictionary): European Industrial Early Warning System

Dokument opisuje identyfikatory panelu, jednolite mapowanie kodów państw UE-27 i działów NACE Rev. 2, flagi jakościowe Eurostatu, definicję zmiennej celu $Y$, cechy wejściowe Modelu A i Modelu B oraz strukturę generowanych plików raportowych.

---

## 1. Jednostka obserwacji i identyfikatory panelu

| Nazwa zmiennej | Typ | Opis | Zakres / domena |
|---|---|---|---|
| `country` | `string` (2 znaki) | Kod państwa UE (standard Eurostat / DG ECFIN) | 27 kodów w audycie; 18 państw w panelu modelowym (Tabela 2) |
| `sector` | `string` (3 znaki) | Dział przetwórstwa przemysłowego wg NACE Rev. 2 | 24 kody: `C10` do `C33` (Tabela 3) |
| `date` | `YYYY-MM` | Miesiąc kalendarzowy obserwacji | Panel modelowy: od `2005-01` do najnowszego dostępnego IPI |
| `year` | `int` | Rok kalendarzowy | `2005` wzwyż |
| `month` | `int` (1-12) | Numer miesiąca kalendarzowego | `1, 2, ..., 12` (kodowany jako efekty stałe w regresji) |
| `split` | `string` | Podział chronologiczny obserwacji | `train` (`<=2022`), `val` (`2023-2024`), `test` (`>=2025`) |

---

## 2. Mapowanie kodów państw (27 państw UE)

Eurostat (`sts_inpr_m`, `sts_inpp_m`, `ei_bsin_m_r2`) oraz DG ECFIN (`industry_subsectors_sa_m_nace2.xlsx`) używają spójnych kodów Eurostatu. **Różnica wobec normy ISO 3166-1 alpha-2 dotyczy Grecji: `EL` w Eurostacie i DG ECFIN zamiast `GR` w ISO-2.** Agregat `EU27_2020` (w DG ECFIN: `EU`) służy wyłącznie jako punkt odniesienia i nie wchodzi do zbioru treningowego.

| Kod projektu (Eurostat / DG ECFIN) | Kod ISO 3166-1 alpha-2 | Nazwa polska | Nazwa angielska | Status w panelu modelowym |
|---|---|---|---|---|
| `AT` | `AT` | Austria | Austria | Włączona (UE-18) |
| `BE` | `BE` | Belgia | Belgium | Włączona (UE-18) |
| `BG` | `BG` | Bułgaria | Bulgaria | Włączona (UE-18) |
| `HR` | `HR` | Chorwacja | Croatia | Wykluczona: brak 2-cyfr. IPI (wyłączenie EBS); PPI dostępne od `2000-01` |
| `CY` | `CY` | Cypr | Cyprus | Wykluczona: brak 2-cyfr. IPI i PPI (wyłączenie EBS) |
| `CZ` | `CZ` | Czechy | Czechia | Włączona (UE-18) |
| `DK` | `DK` | Dania | Denmark | Włączona (UE-18) |
| `EE` | `EE` | Estonia | Estonia | Wykluczona: brak 2-cyfr. IPI w `I21` oraz brak 2-cyfr. PPI (EBS) |
| `FI` | `FI` | Finlandia | Finland | Włączona (UE-18; 8 działów częściowo `@C`) |
| `FR` | `FR` | Francja | France | Włączona (UE-18; brak `C12` w `I21`) |
| `EL` | `GR` | Grecja | Greece | Włączona (UE-18; uwaga na kod `EL` vs `GR`) |
| `ES` | `ES` | Hiszpania | Spain | Włączona (UE-18; brak `C12` `@C`) |
| `NL` | `NL` | Holandia | Netherlands | Włączona (UE-18; 6 działów częściowo `@C`) |
| `IE` | `IE` | Irlandia | Ireland | Wykluczona: 19/24 działów `@C` w IPI oraz brak podsekt. BCS od `2023-02` |
| `LT` | `LT` | Litwa | Lithuania | Włączona (UE-18) |
| `LU` | `LU` | Luksemburg | Luxembourg | Wykluczona: brak 2-cyfr. IPI i PPI (EBS) |
| `LV` | `LV` | Łotwa | Latvia | Wykluczona ze zbioru wspólnego: brak 2-cyfr. PPI (EBS) |
| `MT` | `MT` | Malta | Malta | Wykluczona: brak 2-cyfr. IPI i PPI (EBS); zawieszenie BCS od `2026-05` |
| `DE` | `DE` | Niemcy | Germany | Włączona (UE-18; BCS dla `C12/C30/C33` od `2019-08`) |
| `PL` | `PL` | Polska | Poland | Włączona (UE-18; wszystkie 24 działy aktywne) |
| `PT` | `PT` | Portugalia | Portugal | Włączona (UE-18; brak `C12`, `C19`) |
| `RO` | `RO` | Rumunia | Romania | Włączona (UE-18; 100% kompletności we wszystkich 24 działach) |
| `SK` | `SK` | Słowacja | Slovakia | Wykluczona: brak 2-cyfr. IPI i PPI (EBS) |
| `SI` | `SI` | Słowenia | Slovenia | Wykluczona: brak 2-cyfr. IPI (EBS); PPI dobrowolnie raportowane |
| `SE` | `SE` | Szwecja | Sweden | Włączona (UE-18; 10 działów `@C` w IPI) |
| `HU` | `HU` | Węgry | Hungary | Włączona (UE-18) |
| `IT` | `IT` | Włochy | Italy | Włączona (UE-18; brak `C12` `@C`, luka `2020-04` w BCS) |

---

## 3. Klasyfikacja sektorowa: 24 działy NACE Rev. 2 (`C10-C33`)

W plikach podsektorowych DG ECFIN (`industry_subsectors_sa_m_nace2.xlsx`) działy są opisane numerami arkuszy `10-33` bez prefiksu `C`, mapowanymi w ETL na `C10-C33`.

| Kod NACE | Arkusz DG ECFIN | Nazwa polska | Nazwa angielska |
|---|---|---|---|
| `C10` | `10` | Produkcja artykułów spożywczych | Manufacture of food products |
| `C11` | `11` | Produkcja napojów | Manufacture of beverages |
| `C12` | `12` | Produkcja wyrobów tytoniowych | Manufacture of tobacco products |
| `C13` | `13` | Produkcja wyrobów tekstylnych | Manufacture of textiles |
| `C14` | `14` | Produkcja odzieży | Manufacture of wearing apparel |
| `C15` | `15` | Produkcja skór i wyrobów skórzanych | Manufacture of leather and related products |
| `C16` | `16` | Przemysł drzewny | Manufacture of wood and of products of wood and cork, except furniture |
| `C17` | `17` | Produkcja papieru i wyrobów z papieru | Manufacture of paper and paper products |
| `C18` | `18` | Poligrafia i reprodukcja zapisanych nośników informacji | Printing and reproduction of recorded media |
| `C19` | `19` | Produkcja koksu i produktów rafinacji ropy naftowej | Manufacture of coke and refined petroleum products |
| `C20` | `20` | Produkcja chemikaliów i wyrobów chemicznych | Manufacture of chemicals and chemical products |
| `C21` | `21` | Produkcja wyrobów farmaceutycznych | Manufacture of basic pharmaceutical products and pharmaceutical preparations |
| `C22` | `22` | Produkcja wyrobów z gumy i tworzyw sztucznych | Manufacture of rubber and plastic products |
| `C23` | `23` | Produkcja wyrobów z pozostałych mineralnych surowców niemetalicznych | Manufacture of other non-metallic mineral products |
| `C24` | `24` | Produkcja metali | Manufacture of basic metals |
| `C25` | `25` | Produkcja metalowych wyrobów gotowych | Manufacture of fabricated metal products, except machinery and equipment |
| `C26` | `26` | Produkcja komputerów, wyrobów elektronicznych i optycznych | Manufacture of computer, electronic and optical products |
| `C27` | `27` | Produkcja urządzeń elektrycznych | Manufacture of electrical equipment |
| `C28` | `28` | Produkcja maszyn i urządzeń | Manufacture of machinery and equipment n.e.c. |
| `C29` | `29` | Produkcja pojazdów samochodowych, przyczep i naczep | Manufacture of motor vehicles, trailers and semi-trailers |
| `C30` | `30` | Produkcja pozostałego sprzętu transportowego | Manufacture of other transport equipment |
| `C31` | `31` | Produkcja mebli | Manufacture of furniture |
| `C32` | `32` | Pozostała produkcja wyrobów | Other manufacturing |
| `C33` | `33` | Naprawa, konserwacja i instalowanie maszyn i urządzeń | Repair and installation of machinery and equipment |

---

## 4. Flagi jakościowe i kody braków danych (Eurostat SDMX 2.1)

Braki danych nie są zastępowane zerami. Oryginalne flagi są parsowane i przechowywane rozłącznie od wartości liczbowej.

| Flaga w TSV | Typ komórki | Oficjalne znaczenie (Eurostat SDMX) | Występowanie w oknie `2010-2026` (`I21`, 27x24) |
|---|---|---|---|
| `:` | Brak wartości | Brak danych / jeszcze nieopublikowane | Głównie wyłączenia EBS małych państw oraz nieopublikowany ostatni miesiąc |
| `: @C` | Brak wartości | **Poufne** (*Confidential*), tajemnica statystyczna (Art. 20 rozp. 223/2009) | IPI `SCA`: **9 043** komórek; PPI total: **9 385** komórek |
| `: @N` | Brak wartości | **Nieistotne / nie dotyczy** (*Not significant / Not applicable*) | IPI `SCA`: **13** komórek (głównie `PT`); PPI total: **8** komórek |
| `: u` | Brak wartości | **Niska wiarygodność** (*Low reliability*) | PPI total: **36** komórek; PPI non-dom: **72** komórki |
| `p` | Wartość liczbowa | **Wartość tymczasowa** (*Provisional*), podlega rewizji | IPI `SCA`: **10 615** obs.; IPI `CA`: **7 735** obs.; PPI total: **2 680** obs. |
| `e` | Wartość liczbowa | **Wartość szacunkowa** (*Estimated*) | W `I21` 2010-2026: **0** |
| `d` / `de` | Wartość liczbowa | **Różnica definicji** (*Definition differs*) | W `I21` 2010-2026: **0** |
| `b` | Wartość liczbowa | **Przerwa w szeregu czasowym** (*Break in time series*) | W `I21` 2010-2026 dla C10-C33: **0** |
| `i` | Wartość liczbowa | Wartość imputowana przez agencję statystyczną | W `I21` 2010-2026: **0** |

---

## 5. Zmienna objaśniana ($Y$)

| Nazwa zmiennej | Typ | Źródło i wariant | Formuła | Interpretacja |
|---|---|---|---|---|
| `y_decline_yoy` ($Y_{i,t}$) | `int` $\in \{0, 1\}$ | `sts_inpr_m`, `s_adj=CA`, `unit=I21` | $Y_{i,t} = \mathbf{1}\!\left(\text{IPI}^{CA}_{i,t} < \text{IPI}^{CA}_{i,t-12}\right)$ | `1`: spadek produkcji przemysłowej r/r w miesiącu $t$; `0`: stabilizacja lub wzrost r/r ($\ge 0$). Zgodność z `PCH_SM < 0`: **99,9988%**. |
| `target_ipi_yoy_pct` | `float` | `sts_inpr_m`, `s_adj=CA`, `unit=I21` | $\left(\frac{\text{IPI}^{CA}_{i,t}}{\text{IPI}^{CA}_{i,t-12}} - 1\right)\cdot 100$ | Rzeczywista roczna dynamika IPI w miesiącu docelowym (wyłącznie do raportowania i analizy ex-post, nigdy jako cecha wejściowa). |

---

## 6. Zmienne objaśniające Modelu A (wyłącznie IPI)

Opóźnienia wyznaczane są kalendarzowo (`t - k`). Dla trybu **Nowcasting (`h=0`)** offset wynosi $k=1$, natomiast dla trybu **Forecasting (`h=1`)** $k=2$.

### 6.1. Finalne zmienne bezwymiarowe o niskim VIF (używane w modelach końcowych)

| Zmienna | Źródło i korekta | Formuła (`h=0`, $k=1$; w `h=1` analogicznie $k=2$) | Jednostka |
|---|---|---|---|
| `ipi_carryover_pct` | `sts_inpr_m` (`SCA`, `I21`) | $\left(\frac{\text{IPI}^{SCA}_{i,t-k}}{\text{IPI}^{SCA}_{i,t-12}} - 1\right)\cdot 100$ | % (efekt bazy względem $t-12$) |
| `ipi_mom` | `sts_inpr_m` (`SCA`, `I21`) | $\left(\frac{\text{IPI}^{SCA}_{i,t-k}}{\text{IPI}^{SCA}_{i,t-k-1}} - 1\right)\cdot 100$ | % m/m |
| `ipi_yoy` | `sts_inpr_m` (`CA`, `I21`) | $\left(\frac{\text{IPI}^{CA}_{i,t-k}}{\text{IPI}^{CA}_{i,t-k-12}} - 1\right)\cdot 100$ | % r/r |
| `ipi_trend_3m_6m_pct` | `sts_inpr_m` (`SCA`, `I21`) | $\left(\frac{\text{avg}_{3m}}{\text{avg}_{6m}} - 1\right)\cdot 100$ | % (relacja średniej 3m do 6m) |
| `ipi_cv_6m_pct` | `sts_inpr_m` (`SCA`, `I21`) | $\frac{\text{SD}_{6m}}{\text{avg}_{6m}}\cdot 100$ | % (współczynnik zmienności 6m) |

### 6.2. Surowe zmienne pomocnicze zapisane w plikach panelowych (`data/processed/`)

W plikach panelowych zachowano również bazowe serie poziomów (`ipi_lag_1`, `ipi_lag_3`, `ipi_lag_12`, `ipi_avg_3m`, `ipi_avg_6m`, `ipi_volatility_6m`, `naive_last_y`) na potrzeby analizy porównawczej i diagnostyki współliniowości (VIF).

---

## 7. Zmienne objaśniające Modelu B (Model A + PPI + BCS)

| Zmienna | Rola w Modelu B | Źródło i kod | Formuła (`h=0`) | Formuła (`h=1`) | Jednostka |
|---|---|---|---|---|---|
| `ppi_yoy` | Podstawowa (Core + Full) | `sts_inpp_m` (`NSA`, `I21`) | $\left(\frac{\text{PPI}_{i,t-1}}{\text{PPI}_{i,t-13}} - 1\right)\cdot 100$ | $\left(\frac{\text{PPI}_{i,t-2}}{\text{PPI}_{i,t-14}} - 1\right)\cdot 100$ | % r/r |
| `ppi_mom` | Rozszerzona (Full) | `sts_inpp_m` (`NSA`, `I21`) | $\left(\frac{\text{PPI}_{i,t-1}}{\text{PPI}_{i,t-2}} - 1\right)\cdot 100$ | $\left(\frac{\text{PPI}_{i,t-2}}{\text{PPI}_{i,t-3}} - 1\right)\cdot 100$ | % m/m |
| `industry_confidence` | Podstawowa (Core) | DG ECFIN podsekt. (`COF`, `BS`=SA) | $\text{COF}^{SA}_{i,t}$ | $\text{COF}^{SA}_{i,t-1}$ | Saldo (pp) |
| `industry_confidence_change` | Rozszerzona (Full) | DG ECFIN podsekt. (`COF`, `BS`=SA) | $\text{COF}^{SA}_{i,t} - \text{COF}^{SA}_{i,t-1}$ | $\text{COF}^{SA}_{i,t-1} - \text{COF}^{SA}_{i,t-2}$ | Zmiana salda (pp m/m) |
| `production_expectations` | Rozszerzona (Full) | DG ECFIN podsekt. (`Q5`, `BS`=SA) | $\text{Q5}^{SA}_{i,t}$ | $\text{Q5}^{SA}_{i,t-1}$ | Saldo (pp) |
| `order_books` | Rozszerzona (Full) | DG ECFIN podsekt. (`Q2`, `BS`=SA) | $\text{Q2}^{SA}_{i,t}$ | $\text{Q2}^{SA}_{i,t-1}$ | Saldo (pp) |
| `country_industry_confidence` | Wariant kontrolny makro | Eurostat `ei_bsin_m_r2` (`BS-ICI`, `SA`) | $\text{BS-ICI}^{SA}_{c,t}$ | $\text{BS-ICI}^{SA}_{c,t-1}$ | Saldo krajowe (pp) |
| `country_production_expectations` | Wariant kontrolny makro | Eurostat `ei_bsin_m_r2` (`BS-IPE`, `SA`) | $\text{BS-IPE}^{SA}_{c,t}$ | $\text{BS-IPE}^{SA}_{c,t-1}$ | Saldo krajowe (pp) |
| `country_order_books` | Wariant kontrolny makro | Eurostat `ei_bsin_m_r2` (`BS-IOB`, `SA`) | $\text{BS-IOB}^{SA}_{c,t}$ | $\text{BS-IOB}^{SA}_{c,t-1}$ | Saldo krajowe (pp) |

---

## 8. Słownik plików raportowych (`reports/` i `docs/`)

| Ścieżka pliku | Opis zawartości |
|---|---|
| `reports/data_availability.csv` | Szczegółowy audyt wszystkich 648 par państwo-sektor oraz 27 państw: kompletność, daty, luki, flagi jakościowe i przyczyny braków. |
| `reports/sector_ranking.csv` | Ranking 24 działów NACE `C10-C33` wg kompletności IPI, PPI, BCS i liczebności modeli. |
| `reports/country_ranking.csv` | Ranking 27 państw UE wraz ze statusem wyłączeń EBS, liczbą sektorów `@C` i kompletnością agregatu `C`. |
| `reports/period_comparison.csv` | Porównanie 7 okien czasowych (start `2000` do `2020`) pod kątem kompletności i liczby obserwacji. |
| `reports/model_sample_sizes.csv` | Kaskada utraty obserwacji, porównanie wariantów panelu oraz liczebności podziałów Train / Validation / Test. |
| `reports/publication_lags.csv` | Opóźnienia publikacji (w dniach) dla każdego źródła i każdego z 27 państw. |
| `reports/class_distribution.csv` | Rozkład zmiennej celu $Y \in \{0, 1\}$ według lat, państw i sektorów. |
| `reports/extended_nace_audit.csv` | Dostępność kodów 3- i 4-cyfrowych, sekcji `B`, `C`, `D`, `E36`, grup `MIG_*` oraz agregatu `EU27_2020`. |
| `reports/eda_summary_stats.csv` | Statystyki opisowe zmiennych w podziale na $Y=0$ i $Y=1$ (w tym miara separacji Cohen's $d$). |
| `reports/eda_correlations.csv` | Macierz korelacji Pearsona cech oczyszczonych i zmiennej celu $Y$. |
| `reports/eda_crisis_comparison.csv` | Porównanie zachowania przemysłu w reżimach makroekonomicznych od `2005` r. |
| `reports/final_model_comparison.csv` | Zestawienie wszystkich 11 miar jakości (walidacja, test `2025+`, Walk-Forward od `2015` r.) dla `h=0` i `h=1`. |
| `reports/final_walk_forward_by_year.csv` | Roczne wyniki testu kroczącego Walk-Forward dla wszystkich modeli. |
| `reports/final_coefficients_and_odds_ratios.csv` | Współczynniki standaryzowane, VIF, $p$-value i ilorazy szans (OR) z 95% CI. |
| `reports/final_calibration_table.csv` | Tabele kalibracji przed i po kalibracji Platta. |
| `reports/final_country_metrics.csv` | Skuteczność modeli w rozbiciu na 18 państw UE. |
| `reports/final_sector_metrics.csv` | Skuteczność modeli w rozbiciu na 24 działy NACE. |
| `reports/live_forecasts_latest.csv` | Bieżące prognozy prawdopodobieństwa spadku (0-100%) dla najnowszego prognozowanego miesiąca. |
| `reports/historical_predictions_recent.csv` | Historia prognoz out-of-sample i poziomu produkcji IPI (`2021=100`) od `2020` r. zasilająca wykresy dashboardu. |
| `reports/production_levels_manufacturing_c.csv` | Miesięczny poziom produkcji przemysłowej (oficjalna sekcja `C`, `SCA`, `2021=100`) od `2015` r. dla 18 państw UE i `EU27_2020` (wyłącznie do wykresu porównawczego). |
| `reports/final_evaluation_summary.json` | Zbiorcze metryki, wyniki LRT, bootstrapu i podsumowanie bieżących alertów. |
| `reports/dashboard.html` i `docs/index.html` | Samodzielny interaktywny dashboard HTML (kopia lokalna i wersja pod GitHub Pages). |
| `reports/matrices/*.csv` | Macierze kompletności 27x24 (%) dla wszystkich źródeł i wariantów modeli. |
| `reports/figures/*.png` | Wizualizacje w rozdzielczości 200 DPI (audyt, EDA, ewaluacja modeli i bieżące alerty). |
