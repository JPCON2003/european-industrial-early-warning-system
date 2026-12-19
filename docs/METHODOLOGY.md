# Metodologia badawcza i ograniczenia: European Industrial Early Warning System

Dokument przedstawia założenia metodologiczne projektu, w tym wybór wariantów wyrównania sezonowego i kalendarzowego, definicje horyzontów czasowych (Nowcasting vs Forecasting), zasady zapobiegania wyciekowi danych (*data leakage*), inżynierię cech o niskiej współliniowości (VIF), kalibrację prawdopodobieństw oraz znane ograniczenia statystyczne.

---

## 1. Wybór wariantów wyrównania sezonowego i kalendarzowego (IPI: `sts_inpr_m`)

Audyt zbioru `sts_inpr_m` objął wszystkie trzy warianty korekty (`NSA`, `CA`, `SCA`) oraz pięć jednostek (`I21`, `I15`, `I10`, `PCH_PRE`, `PCH_SM`).

### 1.1. Rok bazowy: `I21` (`2021=100`)
- W ramach wdrożenia rozporządzenia EBS Eurostat przeszedł na rok bazowy **2021=100 (`I21`)**.
- Warianty `I10` i `I15` są historycznie zakończone (ostatnie dane odpowiednio `2017-12` oraz `2023-12`), dlatego jedynym spójnym, aktualizowanym szeregiem jest `I21`.
- Estonia (`EE`, 23 działy) oraz Francja (`FR C12`) były raportowane w `I15` do `2020-12` i `2023-12`, lecz nie zostały przeliczone na `I21`. Ponieważ szeregi te nie posiadają obserwacji w zbiorze testowym, w panelu wykorzystano wyłącznie spójny indeks `I21`.

### 1.2. Empiryczne porównanie korekt dla zmiennej celu $Y$
Na wszystkich 86 650 obserwacjach z okresu `2010-01` do `2026-10` zbadano zgodność zdarzenia spadku produkcji r/r ($Y = 1 \iff \text{IPI}_t < \text{IPI}_{t-12}$):
- **`CA` vs oficjalny `PCH_SM < 0` Eurostatu:** zgodność **99,9988%** (86 591 / 86 592; pojedyncza różnica wynika z zaokrąglenia `PCH_SM` do 0,1 pp wokół zera). Eurostat publikuje dynamiki r/r (`PCH_SM`) na danych wyrównanych kalendarzowo (`CA`), a dynamiki m/m (`PCH_PRE`) na danych wyrównanych sezonowo i kalendarzowo (`SCA`).
- **`CA` vs `SCA`:** zgodność **97,22%** (84 237 / 86 650). Różnica (2,78%) wynika z miesięcznej re-estymacji filtru sezonowego X-13ARIMA-SEATS.
- **`CA` vs `NSA`:** zgodność jedynie **89,89%** (77 457 / 86 170). Ponad **10,1% etykiet $Y$** ulega zniekształceniu na danych niewyrównanych `NSA` z powodu ruchomej Wielkanocy i zmiennej liczby dni roboczych rok do roku.

### 1.3. Zastosowane przypisanie wariantów korekty

| Element modelu | Wybrany wariant `sts_inpr_m` | Uzasadnienie ekonometryczne |
|---|---|---|
| **Zmienna objaśniana $Y$** (`IPI_t < IPI_{t-12}`) | **`CA` (`I21`)** | Eliminuje artefakty dni roboczych i ruchomych świąt (10,1% szumu w `NSA`), zapewnia pełną zgodność z oficjalnym komunikatem r/r Eurostatu (`PCH_SM`) i nie wprowadza dwustronnego wygładzania sezonowego (`SCA`) do zmiennej celu. |
| **Dynamika roczna `ipi_yoy`** | **`CA` (`I21`)** | Pełna spójność definicyjna ze zmienną celu $Y$. |
| **Efekt bazy `ipi_carryover_pct`** | **`SCA` (`I21`)** | Mierzy względne położenie ostatniego znanego poziomu produkcji wobec bazy sprzed 12 miesięcy w skali bezwymiarowej. |
| **Dynamika miesięczna `ipi_mom`** | **`SCA` (`I21`)** | Dynamika m/m bez korekty sezonowej byłaby zdominowana przez regularne spadki wakacyjne i świąteczne. Zgodność z `PCH_PRE`. |
| **Trend (`ipi_trend_3m_6m_pct`) i zmienność (`ipi_cv_6m_pct`)** | **`SCA` (`I21`)** | Średnie krótkookresowe i zmienność z 6 miesięcy mierzą dynamikę cykliczną zamiast stałej amplitudy sezonowej. |

---

## 2. Wybór wariantu cen producentów (PPI)

Porównano trzy zharmonizowane miesięczne zbiory Eurostatu (`unit=I21`, `s_adj=NSA`, `2010-01` do `2026-11`):

| Zbiór Eurostat | Rynek | Obserwacje (27x24) | Kompletność | Aktywne szeregi (/648) | Komórki poufne `@C` |
|---|---|---|---|---|---|
| **`sts_inpp_m`** | **Ogółem (kraj + zagranica)** | **95 386** | **72,51%** | **483** | **9 385** |
| `sts_inppd_m` | Rynek krajowy | 93 838 | 71,34% | 479 | 10 260 |
| `sts_inppnd_m` | Rynek zagraniczny (eksport) | 90 777 | 69,01% | 468 | 11 261 |

Do modelowania wybrano **`sts_inpp_m` (PPI ogółem, `NSA`, `I21`)** z dwóch powodów:
1. **Spójność ekonomiczna z IPI:** Indeks produkcji przemysłowej (`sts_inpr_m`) mierzy całkowity wolumen produkcji wytwarzanej w danym dziale NACE (kraj i eksport łącznie). Ceny całkowite (`sts_inpp_m`) odpowiadają dokładnie temu samemu zakresowi rynku.
2. **Najwyższa kompletność i najmniej utajnień `@C`:** `sts_inpp_m` dostarcza o 1 548 obserwacji więcej niż `sts_inppd_m` i o 4 609 więcej niż `sts_inppnd_m`.

---

## 3. Wskaźniki koniunktury (BCS / ICI)

W projekcie wykorzystano dwa jasno rozdzielone poziomy agregacji badań koniunktury:
1. **Poziom podsektorowy NACE `C10-C33` (główny):** Pliki `industry_subsectors_sa_nace2.zip` (DG ECFIN) zawierają miesięczne, wyrównane sezonowo salda dla wszystkich 24 działów (`89,29%` kompletności dla `COF`, `89,36%` dla `Q5`, `89,59%` dla `Q2`). W Modelu B Core wykorzystano agregat `COF`, a w Modelu B Full jego niezależne składowe `Q5`, `Q2` oraz zmianę `COF` m/m (w celu uniknięcia współliniowości, ponieważ `COF = (Q2 - Q4 + Q5) / 3`).
2. **Poziom krajowy (`ei_bsin_m_r2`, wariant kontrolny makro):** Obejmuje 27 państw UE (`99,85%` kompletności) dla całego przemysłu przetwórczego w kraju. Zmienne te mają prefiks `country_*` i służą wyłącznie jako wariant porównawczy Modelu B (`Model_B_CountryBCS`), nigdy jako wskaźniki sektorowe.

---

## 4. Opóźnienia publikacji, horyzonty czasowe i ochrona przed Data Leakage

### 4.1. Kalendarz dostępności informacji
- **BCS (DG ECFIN / `ei_bsin_m_r2`):** publikacja **2 dni robocze przed końcem miesiąca $t$** (`T-2` dni).
- **PPI (`sts_inpp_m`):** termin prawny EBS `T+30` dni, agregat UE ok. `T+33-35` dni.
- **IPI (`sts_inpr_m`):** termin prawny EBS `1 mies. + 10 dni`, agregat UE ok. `T+45` dni.

### 4.2. Dwa horyzonty operacyjne i zbiór informacyjny $\Omega_{\tau}$
1. **Nowcasting ($h=0$, główny tryb operacyjny):**
   - *Moment sporządzenia prognozy:* ok. 15. dnia miesiąca $t+1$ (bezpośrednio po publikacji $\text{IPI}_{t-1}$, czyli ok. 30 dni przed publikacją oficjalnego $\text{IPI}_t$).
   - *Zbiór informacyjny:* $\text{IPI}$ oraz $\text{PPI}$ znane do **$t-1$**, natomiast ankiety **BCS (`ICI`, `Q5`, `Q2`)** już dla miesiąca **$t$** (zostały opublikowane przed końcem miesiąca $t$).
2. **Ścisły Forecasting ($h=1$, wyprzedzenie pełnomiesięczne):**
   - *Moment sporządzenia prognozy:* ostatni dzień roboczy miesiąca $t-1$, przed rozpoczęciem miesiąca $t$ (ok. 45 dni przed publikacją $\text{IPI}_t$).
   - *Zbiór informacyjny:* $\text{IPI}$ oraz $\text{PPI}$ znane dopiero do **$t-2$** (plus znany od 10 miesięcy historyczny indeks bazowy $\text{IPI}_{t-12}$ do konstrukcji efektu bazy), natomiast **BCS** do **$t-1$**. Wyklucza to ukryty wyciek informacji związany z 45-dniowym opóźnieniem publikacji IPI.

### 4.3. Protokół zapobiegania Data Leakage
1. **Opóźnienia kalendarzowe (`shift_ym(t, -k)`):** Wszystkie opóźnienia są wyliczane względem kalendarza `YYYY-MM`, nigdy przez przesunięcie wiersza `.shift(k)`.
2. **Wsteczne okna ruchome:** Średnie kroczące (3m, 6m) oraz zmienność 6m wymagają pełnego ciągu kalendarzowych miesięcy z przeszłości bez żadnych danych z okresu docelowego.
3. **Standaryzacja i kalibracja wyłącznie out-of-sample:** Średnie, odchylenia standardowe i przycinanie obserwacji skrajnych (`[-6 SD, +6 SD]`) dopasowywane są wyłącznie na próbie treningowej; parametry kalibracji Platta wyłącznie na próbie walidacyjnej (lub na poprzednim roku w procedurze Walk-Forward).
4. **Chronologiczny podział danych:**
   - **Trening:** `2005-01` do `2022-12` (78 403 obs. w `h=0`).
   - **Walidacja:** `2023-01` do `2024-12` (8 838 obs.).
   - **Test (hold-out):** `2025-01` do najnowszego dostępnego miesiąca (`2026-10`: 7 992 obs.).
   - **Walidacja krocząca (Walk-Forward):** 12 kolejnych lat `2015-2026` z oknem rozszerzającym i kroczącą kalibracją Platta.

### 4.4. Brak historycznych migawek (real-time vintages) i rewizje danych
- API Eurostatu i archiwa DG ECFIN udostępniają wyłącznie zrewidowane szeregi bieżące, bez archiwum wersji historycznych (*vintage triangles*).
- Oznacza to obecność rewizji wartości tymczasowych (`p`) w ostatnich miesiącach oraz wpływ comiesięcznej re-estymacji filtrów sezonowych (`SCA`, `SA`).
- Ryzyko to ograniczono przez zastosowanie niewygładzanego sezonowo `CA` dla zmiennej celu $Y$, przetestowanie ścisłego horyzontu $h=1$ oraz zaprojektowanie tabeli niemutowalnych migawek `fact_early_warning_forecasts` w schemacie PostgreSQL (`sql/schema.sql`) do gromadzenia przyszłej historii *real-time*.

---

## 5. Niezbilansowany panel i strategia selekcji państw

Zgodnie z rozporządzeniem **EBS (EU) 2019/2152** 7 małych państw UE (`CY, EE, HR, LU, MT, SI, SK`) nie raportuje do Eurostatu 2-cyfrowego IPI `C10-C33`, Łotwa (`LV`) nie raportuje 2-cyfrowego PPI, a Irlandia (`IE`) ma 19 z 24 działów utajnionych (`@C`) oraz przerwane podsektorowe BCS od `2023-02`.

Aby zachować maksymalną jakość bez sztucznej imputacji i bez mieszania agregatu sekcji `C` z działami `C10-C33`, zastosowano **niezbilansowany panel 18 państw UE i wszystkich 24 działów NACE (`C10-C33`)**, obejmujący **370 par państwo-sektor** o kompletności co najmniej 80% w oknie od `2010-01`.

---

## 6. Estymacja, diagnostyka współliniowości i ewaluacja

- **Rozwiązanie współliniowości (VIF):** Surowe poziomy indeksów (`ipi_lag_1`, `ipi_avg_3m`, `ipi_avg_6m`) generowały `VIF = 523,2`. Zastąpienie ich cechami bezwymiarowymi (`ipi_carryover_pct`, `ipi_mom`, `ipi_yoy`, `ipi_trend_3m_6m_pct`, `ipi_cv_6m_pct`) oraz rozdzielenie `COF` od składowych `Q5`/`Q2` zredukowało maksymalny VIF do **`1,64`** (`h=0`) i **`1,44`** (`h=1`).
- **Implementacja równoległa (Python i R):** Estymację największej wiarygodności (IRLS / `glm(..., family = binomial)`), kodowanie efektów stałych (`country`, `sector`, `month`), kalibrację Platta oraz testy statystyczne (LRT, klastrowany bootstrap po miesiącach, test DeLonga, błędy `vcovCL`) zaimplementowano zarówno w Pythonie (`scripts/train_and_evaluate.py`), jak i w R (`R/logistic_models.R`).
- **Zestaw 11 miar jakości:** Accuracy, Precision, Recall, Specificity, F1-score, ROC-AUC, PR-AUC, Log Loss, Brier Score, macierze pomyłek oraz krzywe kalibracji (ECE), porównane względem naiwnego benchmarku utrzymania ostatniego znanego kierunku zmian produkcji.
