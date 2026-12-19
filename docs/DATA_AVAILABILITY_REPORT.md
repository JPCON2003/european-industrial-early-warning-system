# Raport audytu dostępności danych: European Industrial Early Warning System

**Data pobrania danych z API:** 2026-12-16  
**Zakres audytu:** 27 państw członkowskich UE x 24 działy przetwórstwa przemysłowego NACE Rev. 2 (`C10-C33`) = 648 kombinacji państwo-sektor  
**Skrypt odtwarzalny:** [`scripts/audit_data_availability.py`](../scripts/audit_data_availability.py)  
**Dokumenty powiązane:** [`DATA_SOURCES.md`](DATA_SOURCES.md) | [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md) | [`METHODOLOGY.md`](METHODOLOGY.md) | [`FINAL_REPORT.md`](FINAL_REPORT.md)

---

## 1. Podsumowanie audytu

Przeprowadzono pełny audyt empiryczny oparty na rzeczywistych danych pobranych bezpośrednio z publicznych API Eurostatu (SDMX 2.1, JSON-stat 2.0, TOC, ESMS) oraz oficjalnych archiwów Komisji Europejskiej (DG ECFIN, Business and Consumer Surveys). W analizie nie zastosowano danych syntetycznych ani zastępowania braków zerami.

### Najważniejsze ustalenia

1. **Bezpłatne i otwarte źródła:** Wszystkie zweryfikowane źródła (Eurostat i DG ECFIN) są publiczne, nie wymagają rejestracji ani kluczy API, działają na licencji CC BY 4.0 (Decyzja KE 2011/833/UE) i nadają się do automatycznej synchronizacji.
2. **Dostępność podsektorowych badań koniunktury (BCS):** W odróżnieniu od zbioru Eurostatu `ei_bsin_m_r2` (poziom krajowy, `99,85%` kompletności dla 27 państw), archiwa **DG ECFIN (`industry_subsectors_sa_nace2.zip`) dostarczają miesięczne wskaźniki koniunktury dla wszystkich 24 działów NACE `C10-C33`** w 27 państwach UE: kompletność **89,29% dla ICI (`COF`)**, **89,36% dla Production Expectations (`Q5`)** oraz **89,59% dla Order Books (`Q2`)** (610 z 648 aktywnych szeregów).
3. **Wyłączenia małych państw w rozporządzeniu EBS:** Zgodnie z rozporządzeniem (UE) 2019/2152 (European Business Statistics) małe państwa członkowskie UE podlegają uproszczonemu raportowaniu i nie przekazują do Eurostatu 2-cyfrowych działów `C10-C33` (raportują natomiast agregat sekcji `C`, *Manufacturing*, z kompletnością bliską 100%):
   - W **IPI (`sts_inpr_m`, `I21`)** dane 2-cyfrowe są dostępne dla **20 z 27 państw UE** (brak dla 7 państw: `CY, EE, HR, LU, MT, SI, SK`; Estonia raportowała 23 działy w starym `I15` do `2020-12`).
   - W **PPI ogółem (`sts_inpp_m`, `I21`)** dane 2-cyfrowe są dostępne dla **21 z 27 państw UE** (brak dla 6 państw: `CY, EE, LU, LV, MT, SK`; `HR` i `SI` raportują PPI dobrowolnie, natomiast `LV` raportuje wyłącznie IPI).
   - Część wspólna (państwa mające jednocześnie 2-cyfrowe IPI i PPI) obejmuje **19 z 27 państw UE** (a po wykluczeniu Irlandii `IE` ze względu na 19/24 działów poufnych `@C` i brak podsektorowego BCS po `2023-01`: **18 państw** z kompletnymi danymi w panelu docelowym).
4. **Pokrycie 24 działów NACE (`C10-C33`):** Wszystkie 24 działy są dostępne w obu modelach. Dwa działy mają niższą kompletność z powodu tajemnicy statystycznej (`@C`): `C12` (tytoń, 7 państw we wspólnym zbiorze) oraz `C19` (koks i rafinacja ropy, 11 państw). Pozostałe 22 działy przekraczają 81% kompletności IPI wśród 20 raportujących państw.
5. **Wielkość zbioru:**
   - Okno **`2010-01` do `2026-10`** (202 mies.): **86 575 obserwacji** dla Modelu A (`h=0`), **77 240 obserwacji** dla pełnego Modelu B z podsektorowym BCS (wspólny zbiór porównawczy, 399 par) oraz **79 812 obserwacji** dla Modelu B z krajowym BCS.
   - Okno **`2005-01` do `2026-10`** (262 mies.): porównywalna kompletność (**58,39% vs 59,01%**), ale aż **99 128 obserwacji** we wspólnym zbiorze (+28,3% danych; 95 233 obs. po filtrze jakości 18 państw x 370 par) i włączenie **kryzysu finansowego 2008-2009** (`Y = 1` sięgnęło `82,78%`).
6. **Zbilansowanie zmiennej celu $Y$:** W oknie `2010-2026` spadki produkcji r/r (`Y = 1` na indeksie `CA I21`) stanowią **44,01%** wszystkich obserwacji IPI (**44,27%** we wspólnym zbiorze: `34 196` przypadków `Y = 1` wobec `43 044` przypadków `Y = 0`).

---

## 2. Podsumowanie weryfikacji źródeł

Szczegółowe endpointy API, DOI, limity zapytań i warunki licencji znajdują się w [`docs/DATA_SOURCES.md`](DATA_SOURCES.md). Poniżej zestawienie parametrów zweryfikowanych `2026-12-16`:

| Zbiór | Źródło | Status HTTP | Ostatnia aktualizacja | Najwcześniejszy mies. | Najnowszy mies. | Koszt / Rejestracja / Klucz API | Kompletność `2010-2026` (27x24) |
|---|---|---|---|---|---|---|---|
| `sts_inpr_m` (`SCA`, `I21`) | Eurostat SDMX 2.1 | `200 OK` | `2026-12-16 11:00` | `1953-01` | `2026-10` | 0 zł / brak / brak | **66,29%** (86 774 / 130 896) |
| `sts_inpr_m` (`CA`, `I21`) | Eurostat SDMX 2.1 | `200 OK` | `2026-12-16 11:00` | `1953-01` | `2026-10` | 0 zł / brak / brak | **66,27%** (86 739 / 130 896) |
| `sts_inpp_m` (`NSA`, `I21`) | Eurostat SDMX 2.1 | `200 OK` | `2026-12-16 11:00` | `1976-01` | `2026-11` | 0 zł / brak / brak | **72,51%** (95 386 / 131 544) |
| `sts_inppd_m` (`NSA`, `I21`) | Eurostat SDMX 2.1 | `200 OK` | `2026-12-16 11:00` | `1975-01` | `2026-11` | 0 zł / brak / brak | **71,34%** (93 838 / 131 544) |
| `sts_inppnd_m` (`NSA`, `I21`) | Eurostat SDMX 2.1 | `200 OK` | `2026-12-16 11:00` | `1962-01` | `2026-11` | 0 zł / brak / brak | **69,01%** (90 777 / 131 544) |
| `industry_subsectors_sa_nace2` (`COF`) | KE (DG ECFIN, ZIP/XLSX) | `200 OK` | `2026-11-27` | `1985-01` | `2026-11` | 0 zł / brak / brak | **89,29%** (117 461 / 131 544) |
| `industry_subsectors_sa_nace2` (`Q5`) | KE (DG ECFIN, ZIP/XLSX) | `200 OK` | `2026-11-27` | `1985-01` | `2026-11` | 0 zł / brak / brak | **89,36%** (117 554 / 131 544) |
| `industry_subsectors_sa_nace2` (`Q2`) | KE (DG ECFIN, ZIP/XLSX) | `200 OK` | `2026-11-27` | `1985-01` | `2026-11` | 0 zł / brak / brak | **89,59%** (117 847 / 131 544) |
| `ei_bsin_m_r2` (`BS-ICI`, `SA`, krajowy) | Eurostat SDMX 2.1 | `200 OK` | `2026-11-27 11:00` | `1980-01` | `2026-11` | 0 zł / brak / brak | **99,85%** (5 473 / 5 481, 27 krajów) |

---

## 3. Kompletność danych, flagi jakościowe i klasyfikacja 648 kombinacji

Pełne zestawienie dla 648 kombinacji zawiera [`reports/data_availability.csv`](../reports/data_availability.csv), a 10 macierzy procentowych folder [`reports/matrices/`](../reports/matrices/).

### 3.1. Rozkład 648 par państwo-sektor według 5 klas dostępności (`2010-01` do `2026-10/11`)

| Zbiór / macierz | Plik CSV / Heatmap | 100% (pełna) | 95%-<100% (b. dobra) | 80%-<95% (częściowa) | >0%-<80% (niewyst.) | 0% (brak) | Średnia 27x24 |
|---|---|---:|---:|---:|---:|---:|---:|
| **1. IPI (`sts_inpr_m`, SCA, I21)** | [`ipi_availability.csv`](../reports/matrices/ipi_availability.csv) / [heatmapa](../reports/figures/heatmap_ipi_availability.png) | 372 | 50 | 5 | 10 | 211 | **66,29%** |
| **2. PPI total (`sts_inpp_m`, NSA, I21)** | [`ppi_availability.csv`](../reports/matrices/ppi_availability.csv) / [heatmapa](../reports/figures/heatmap_ppi_availability.png) | 65 | 390 | 8 | 20 | 165 | **72,51%** |
| **3. ICI podsektorowy (DG ECFIN `COF`)** | [`ici_availability.csv`](../reports/matrices/ici_availability.csv) / [heatmapa](../reports/figures/heatmap_ici_availability.png) | 489 | 57 | 9 | 55 | 38 | **89,29%** |
| **4. Production Expectations (`Q5`)** | [`production_expectations_availability.csv`](../reports/matrices/production_expectations_availability.csv) / [heatmapa](../reports/figures/heatmap_production_expectations_availability.png) | 490 | 56 | 9 | 55 | 38 | **89,36%** |
| **5. Order Books (`Q2`)** | [`order_books_availability.csv`](../reports/matrices/order_books_availability.csv) / [heatmapa](../reports/figures/heatmap_order_books_availability.png) | 494 | 56 | 8 | 52 | 38 | **89,59%** |
| **6. Model A (Nowcasting $h=0$)** | [`model_a_availability.csv`](../reports/matrices/model_a_availability.csv) / [heatmapa](../reports/figures/heatmap_model_a_availability.png) | 371 | 47 | 8 | 10 | 212 | **66,14%** |
| **7. Model B pełny (BCS podsektorowy)** | [`model_b_availability.csv`](../reports/matrices/model_b_availability.csv) / [heatmapa](../reports/figures/heatmap_model_b_availability.png) | 288 | 72 | 10 | 29 | 249 | **59,01%** |
| **8. Wspólny zbiór porównawczy A vs B** | [`common_sample_availability.csv`](../reports/matrices/common_sample_availability.csv) / [heatmapa](../reports/figures/heatmap_common_sample_availability.png) | 288 | 72 | 10 | 29 | 249 | **59,01%** |
| *Dodatkowo: BCS krajowy (`ei_bsin_m_r2`)* | [`country_bcs_availability.csv`](../reports/matrices/country_bcs_availability.csv) (27 państw) | 25/27 | 2/27 (`IT`, `MT`) | 0 | 0 | 0 | **99,85%** |

> **Uwaga dot. PPI (`95%-<100%`):** 3 państwa (`DK`, `HR`, `LT`) opublikowały już indeks za **`2026-11`** (203 mies.), podczas gdy pozostałych 18 raportujących państw miało w dniu `2026-12-16` najnowszy odczyt za **`2026-10`** (202/203 = `99,51%`). Wynika to z 1-miesięcznej różnicy w kalendarzu publikacji, a nie z luk historycznych.

### 3.2. Dekompozycja przyczyn braków, flagi jakościowe, luki i duplikaty (`2010-2026`)

| Wskaźnik | Dostępne obs. | Brakujące obs. | Poufne (`@C`) | Nie dotyczy (`@N`) | Jeszcze nieopubl. (trailing) | Historyczne / brak szeregu (EBS) | Tymczasowe (`p`) | Przerwy (`b`) / Szac. (`e`) | Niska wiaryg. (`u`) | Duplikaty | Szeregi z lukami wewn. (maks. luka) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `IPI_SCA_I21` | 86 774 | 44 122 | **9 043** | 13 | 42 | 35 024 | **10 615** | 0 / 0 | 0 | **0** | 13 (maks. 144 mies., `LV-C30` `@C`) |
| `IPI_CA_I21` | 86 739 | 44 157 | **9 078** | 13 | 42 | 35 024 | **7 735** | 0 / 0 | 0 | **0** | 12 (maks. 144 mies., `LV-C30` `@C`) |
| `PPI_TOTAL_NSA_I21` | 95 386 | 36 158 | **9 385** | 8 | 462 | 26 303 | **2 680** | 0 / 0 | 36 | **0** | 19 (maks. 129 mies., `BE-C18/C30` `@C`) |
| `ICI_COF_SA` (DG ECFIN) | 117 461 | 14 083 | 0 | 0 | 3 149 | 10 934 | 0 | 0* / 0 | 0 | **0** | 32 (maks. 160 mies., `AT-C15`) |
| `BS-ICI_SA` (`ei_bsin_m_r2`) | 5 473 | 8 | 0 | 0 | 7 (`MT`) | 1 (`IT 2020-04`) | 0 | 0* / 0 | 0 | **0** | 1 (maks. 1 mies., `IT 2020-04`) |

*\*Zdarzenia metodologiczne w BCS (arkusz `INFO` DG ECFIN, zapisane w [`data_availability.csv`](../reports/data_availability.csv)):*
- **Estonia (`EE`, V-XI 2026):** Zawieszenie badań V-X 2026; po wznowieniu w XI 2026 szeregi podsektorowe mogą mieć przerwę porównywalności od maja 2026.
- **Malta (`MT`, od V 2026):** Tymczasowe zawieszenie badań BCS ze względu na zmianę instytutu partnerskiego (brak `2026-05` do `2026-11`).
- **Irlandia (`IE`, od II 2023):** Wstrzymanie publikacji podsektorowych BCS po `2023-01` (dane krajowe `ei_bsin_m_r2` są publikowane bez przerwy do `2026-11`).
- **Włochy (`IT`, IV 2020 i II 2024):** Jednomiesięczna luka `2020-04` (lockdown COVID-19) oraz aktualizacja wag na wartość dodaną 2021 od I 2021.
- **Holandia (`NL`, II 2026):** Odtajnienie części wcześniej poufnych podsektorów od VII 2023.
- **Niemcy (`DE`):** Podsektory `C12`, `C30`, `C33` publikowane od `2019-08` (przy 100% kompletności pozostałych 21 działów).

---

## 4. Analiza zakresu czasowego

Pełne porównanie 7 okien czasowych zapisano w [`reports/period_comparison.csv`](../reports/period_comparison.csv) i na wykresie [`reports/figures/period_comparison.png`](../reports/figures/period_comparison.png).

| Okres | Mies. (do `2026-10`) | Teoretyczne (27x24) | IPI kompletność | PPI kompletność | ICI podsekt. kompletność | Model A (`h=0`) | Model B pełny: BCS podsekt. (Wspólny `h=0`) | Model B pełny: BCS krajowy (`h=0`) | Kompletność wspólnego zbioru | Aktywne pary / kraje / sektory |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`2000-2026`** | 322 | 208 656 | 67,50% | 70,84% | 82,59% | 136 625 | 111 901 | 120 441 | 53,63% | 403 / 19 / 24 |
| **`2005-2026`** | 262 | 169 776 | 66,99% | 72,80% | 87,34% | **113 511** | **99 128** | **103 582** | **58,39%** | **399 / 19 / 24** |
| **`2010-2026`** | 202 | 130 896 | 66,27% | 72,82% | 89,32% | **86 575** | **77 240** | **79 812** | **59,01%** | **399 / 19 / 24** |
| **`2012-2026`** | 178 | 115 344 | 66,15% | 72,81% | 89,48% | 76 148 | 68 053 | 70 265 | 59,00% | 399 / 19 / 24 |
| **`2015-2026`** | 142 | 92 016 | 66,00% | 72,73% | 89,59% | 60 582 | 54 266 | 55 962 | 58,97% | 398 / 19 / 24 |
| **`2018-2026`** | 106 | 68 688 | 65,96% | 72,64% | 89,35% | 45 168 | 40 395 | 41 643 | 58,81% | 395 / 19 / 24 |
| **`2020-2026`** | 82 | 53 136 | 65,88% | 72,56% | 88,76% | 34 873 | 31 094 | 32 114 | 58,52% | 393 / 19 / 24 |

### Przydatność danych sprzed 2010 roku
1. **Bufor do obliczenia opóźnień:** Pobranie historii od `2008-11` (dla startu `2010`) lub `2003-11` (dla startu `2005`) pozwala obliczyć `ipi_lag_12`, `ipi_yoy`, `ppi_yoy` i zmienność 6m bez utraty pierwszego roku obserwacji.
2. **Włączenie lat `2005-2009` do próby treningowej:** Przesunięcie startu z `2010-01` na **`2005-01`** obniża kompletność wspólnego zbioru jedynie o **0,62 pp** (`59,01%` do `58,39%`), zachowuje tę samą liczbę państw i sektorów, zwiększa próbę o **+21 888 obserwacji (+28,3%)** i włącza pełny cykl **Globalnego Kryzysu Finansowego 2008-2009** (`Y=1` w 2008: `57,4%`, w 2009: `82,8%`). Cofanie przed 2005 r. (`2000-2004`) obniża kompletność do `53,63%`. Dlatego do docelowego modelowania wybrano start od **`2005-01`**.

---

## 5. Ranking 24 działów NACE, 27 państw UE i porównanie 3 wariantów panelu

### 5.1. Ranking wszystkich 24 działów NACE `C10-C33`

Pełna tabela: [`reports/sector_ranking.csv`](../reports/sector_ranking.csv) | wykres: [`reports/figures/completeness_by_sector.png`](../reports/figures/completeness_by_sector.png).

| Ranga | Dział | Nazwa polska | IPI (27 państw) | IPI (wśród 20 raport.) | PPI total (27) | ICI podsekt. (27) | Model A (obs. / kraje) | Wspólny A/B (obs. / kraje) | Wspólny % (27) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `C16` | Przemysł drzewny | 74,04% | 99,95% | 77,43% | 96,55% | 4 038 / 20 | 3 712 / 19 | 68,06% |
| 2 | `C23` | Surowce niemetaliczne | 74,04% | 99,95% | 77,32% | 97,56% | 4 038 / 20 | 3 700 / 19 | 67,84% |
| 3 | `C31` | Produkcja mebli | 70,31% | 94,93% | 77,43% | 93,85% | 3 835 / 19 | 3 631 / 18 | 66,57% |
| 4 | `C25` | Wyroby metalowe gotowe | 70,30% | 94,90% | 77,45% | 97,56% | 3 826 / 19 | 3 622 / 18 | 66,41% |
| 5 | `C28` | Maszyny i urządzenia | 70,30% | 94,90% | 74,86% | 97,56% | 3 826 / 19 | 3 622 / 18 | 66,41% |
| 6 | `C24` | Produkcja metali | 69,93% | 94,41% | 77,38% | 90,31% | 3 801 / 19 | 3 590 / 18 | 65,82% |
| 7 | `C10` | Artykuły spożywcze | 70,33% | 94,95% | 77,45% | 97,48% | 3 836 / 19 | 3 505 / 18 | 64,26% |
| 8 | `C17` | Papier i wyroby z papieru | 70,33% | 94,95% | 73,77% | 96,61% | 3 836 / 19 | 3 430 / 17 | 62,89% |
| 9 | `C32` | Pozostała produkcja | 70,33% | 94,95% | 71,14% | 95,35% | 3 836 / 19 | 3 430 / 17 | 62,89% |
| 10 | `C29` | Pojazdy samochodowe | 66,63% | 89,95% | 77,45% | 90,48% | 3 634 / 18 | 3 430 / 17 | 62,89% |
| 11 | `C27` | Urządzenia elektryczne | 70,33% | 94,95% | 76,08% | 96,93% | 3 836 / 19 | 3 423 / 18 | 62,76% |
| 12 | `C13` | Wyroby tekstylne | 66,65% | 89,98% | 77,30% | 96,39% | 3 635 / 18 | 3 415 / 17 | 62,61% |
| 13 | `C18` | Poligrafia i nośniki | 70,28% | 94,88% | 73,77% | 97,23% | 3 833 / 19 | 3 403 / 18 | 62,39% |
| 14 | `C14` | Produkcja odzieży | 66,56% | 89,85% | 75,10% | 93,83% | 3 606 / 18 | 3 391 / 17 | 62,17% |
| 15 | `C26` | Komputery i elektronika | 65,95% | 89,03% | 74,73% | 90,15% | 3 562 / 18 | 3 380 / 17 | 61,97% |
| 16 | `C22` | Guma i tworzywa sztuczne | 70,33% | 94,95% | 73,77% | 97,56% | 3 836 / 19 | 3 308 / 17 | 60,65% |
| 17 | `C11` | Produkcja napojów | 67,38% | 90,97% | 77,43% | 94,95% | 3 666 / 19 | 3 259 / 17 | 59,75% |
| 18 | `C20` | Chemikalia | 63,40% | 85,59% | 77,45% | 97,56% | 3 458 / 18 | 3 254 / 17 | 59,66% |
| 19 | `C21` | Farmaceutyki | 60,58% | 81,78% | 70,10% | 80,10% | 3 304 / 18 | 3 127 / 16 | 57,33% |
| 20 | `C15` | Skóry i wyroby skórzane | 62,01% | 83,71% | 71,37% | 84,00% | 3 369 / 17 | 2 965 / 16 | 54,36% |
| 21 | `C30` | Pozostały sprzęt transp. | 63,97% | 86,36% | 70,13% | 81,97% | 3 471 / 18 | 2 882 / 16 | 52,84% |
| 22 | `C33` | Naprawa i instal. maszyn | 70,28% | 94,88% | 59,50% | 82,87% | 3 833 / 19 | 2 675 / 16 | 49,05% |
| 23 | `C19` | Koks i rafinacja ropy | 49,12% | 66,31% | 54,70% | 56,56% | 2 638 / 14 | 2 005 / 11 | 36,76% |
| 24 | `C12` | Wyroby tytoniowe | 37,62% | 50,79% | 47,22% | 39,68% | 2 022 / 11 | 1 081 / 7 | 19,82% |

Wszystkie 24 działy mają realne obserwacje i zostały uwzględnione w niezbilansowanym panelu (nawet najsłabsze `C12` ma `1 081` obserwacji w 7 krajach, a `C19` `2 005` obserwacji w 11 krajach).

### 5.2. Ranking 27 państw UE

Pełne dane: [`reports/country_ranking.csv`](../reports/country_ranking.csv) | wykres: [`reports/figures/completeness_by_country.png`](../reports/figures/completeness_by_country.png). Państwa dzielą się na 4 grupy:
1. **Wysoka kompletność (16 państw, wspólny zbiór `78,4%-100,0%`):** `RO` (100,0%), `EL` (98,25%), `PL` (97,63%), `BG` (95,83%), `FR` (95,83%), `ES` (94,82%), `IT` (94,12%), `CZ` (92,99%), `DE` (92,24% z BCS podsekt., 99,7% z krajowym), `HU` (91,21%), `NL` (89,56%), `BE` (89,46%), `AT` (85,81%), `DK` (84,41%), `LT` (83,33%), `PT` (78,38%).
2. **Ograniczenia z powodu tajemnicy `@C` (3 państwa):** `SE` (65,22%, 10 działów `@C` w IPI), `FI` (55,88%, 8 działów `@C`), `IE` (8,25% = 400 obs. z podsekt. BCS; 19 działów `@C` i wstrzymane podsektorowe BCS od `2023-02`).
3. **Asymetria EBS (3 państwa):** `LV` (Łotwa, 83,62% w Modelu A, ale `0%` w 2-cyfr. PPI); odwrotnie `HR` (Chorwacja, 100% w 2-cyfr. PPI od `2000-01`) i `SI` (Słowenia, 90,97% w 2-cyfr. PPI), które nie publikują 2-cyfr. IPI.
4. **Wyłączenie małych państw EBS z 2-cyfr. IPI i PPI (5 państw):** `CY`, `EE`, `LU`, `MT`, `SK` (mają `0%` w 2-cyfr. IPI/PPI `I21`, natomiast 99,5%-100% w agregacie sekcji `C`).

### 5.3. Porównanie trzech wariantów panelu (`2010-2026`, Nowcasting `h=0`)

Szczegóły w [`reports/model_sample_sizes.csv`](../reports/model_sample_sizes.csv):

| Wariant | Definicja | Państwa aktywne | Sektory NACE | Aktywne pary (/648) | Obserwacje (wspólny zbiór) | % panelu teoret. | Charakterystyka |
|---|---|---:|---:|---:|---:|---:|---|
| **Wariant 1** | Niezbilansowany panel: wszystkie dostępne kombinacje spośród 27 państw x 24 działów | 19 (20 w Modelu A) | **24 / 24** | **399** (436 w A) | **77 240** *(99 128 w `2005-2026`)* | 59,01% | Maksymalna liczba obserwacji, ale obejmuje pocięte serie (m.in. `IE` kończące się w `2023-01`). |
| **Wariant 2** | Tylko sektory o kompletności IPI >= 80% wśród 20 raportujących państw (wyklucza `C12` i `C19`) | 19 | 22 / 24 | 381 | 74 154 | 56,65% | Utrata 3 086 obs. (-4,0%) kosztem rezygnacji z działów `C12` i `C19`. |
| **Wariant 3 (WYBRANY DO MODELOWANIA)** | Wszystkie pary państwo-sektor spełniające próg jakości >= 80% kompletności we wspólnym zbiorze | **18** (bez `IE`) | **24 / 24** | **370** | **74 368** *(95 233 w `2005-2026`)* | 56,81% | Zachowuje wszystkie 24 sektory i 96,3% obserwacji przy usunięciu uciętych szeregów (`IE`, `DE-C12/C30/C33`, `AT-C15`). |
| *Wariant 3b* | Próg jakości >= 90% kompletności we wspólnym zbiorze | 18 | 24 / 24 | 365 | 73 518 | 56,17% | Wyższa jednorodność kosztem utraty 5 par (-850 obs. względem Wariantu 3). |

---

## 6. Kaskada liczebności zbiorów i rozkład zmiennej objaśnianej $Y$

### 6.1. Kaskada (waterfall) utraty obserwacji (`2010-01` do `2026-10`, 202 mies.)

| Etap filtracji / konstrukcji cech | Nowcasting (`h=0`) | Forecasting (`h=1`) | Utrata wzgl. poprzedniego etapu (`h=0`) | Główna przyczyna utraty |
|---|---:|---:|---:|---|
| 0. Panel teoretyczny (27 x 24 x 202) | 130 896 | 130 896 | - | - |
| 1. Surowe IPI (`sts_inpr_m`, `CA`, `I21`) | 86 739 | 86 739 | -44 157 | 7 małych państw EBS (-33 936), poufność `@C` (-9 078), braki/opóźnienia (-1 143) |
| 2. Zmienna celu $Y_t$ (`IPI_t`, `IPI_{t-12}`) | 86 650 | 86 650 | -89 | Pierwsze 12 mies. dla kilku szeregów startujących po 2010 (np. `BG-C19`) |
| 3. **Model A** (pełny zestaw opóźnień i zmienności) | **86 575** | **86 557** | -75 | Krawędzie luk wewnętrznych (`@C`) wymagające 6 kolejnych mies. + `lag_12` |
| 4. Model B podstawowy (`ppi_yoy` + podsekt. `ICI`) | 77 287 | 77 283 | -9 288 | Brak 2-cyfr. PPI dla `LV` (-4 054), braki PPI `@C` i braki podsekt. BCS (`IE` od `2023-02`) |
| 5. **Model B pełny = Wspólny zbiór porównawczy** | **77 240** | **77 236** | -47 | Wymóg `ppi_mom`, `ICI_change`, `Q5`, `Q2` |
| *5b. Model B pełny (z krajowym BCS `ei_bsin_m_r2`)* | *79 812* | *79 801* | *+2 572* | Odzyskuje m.in. `IE` `2023-2026` (+670 obs.) i `DE C12/C30/C33` (+363 obs.) |

### 6.2. Podział chronologiczny wspólnego zbioru (`h=0`)

| Podzbiór | Wariant `2010-2026` (obs. / udział) | Wariant `2005-2026` (obs. / udział) | Panel finalny Wariant 3 (`2005-2026`, 18 państw x 370 par) |
|---|---:|---:|---:|
| **Trening** (`2010-2022` / `2005-2022`) | 59 996 (`77,67%`) | 81 884 (`82,60%`) | **78 403** (`82,33%`) |
| **Walidacja** (`2023-2024`) | 9 053 (`11,72%`) | 9 053 (`9,13%`) | **8 838** (`9,28%`) |
| **Test** (`2025-2026`, do `2026-10`) | 8 191 (`10,60%`) | 8 191 (`8,26%`) | **7 992** (`8,39%`) |
| **Razem** | **77 240** (`100,0%`) | **99 128** (`100,0%`) | **95 233** (`100,0%`) |

### 6.3. Rozkład zmiennej objaśnianej $Y$ (spadek produkcji r/r)

Szczegóły: [`reports/class_distribution.csv`](../reports/class_distribution.csv) oraz [`reports/figures/class_distribution.png`](../reports/figures/class_distribution.png):
- **Ogółem (`2010-2026`, cały cel IPI):** `Y = 0`: **48 516** (`55,99%`) | `Y = 1`: **38 134** (`44,01%`).
- **We wspólnym zbiorze porównawczym (`2010-2026`):** `Y = 0`: **43 044** (`55,73%`) | `Y = 1`: **34 196** (`44,27%`).
- **Rozkład według lat:** Szczyty spadków przypadają na lata kryzysowe: **2009 (`82,78%`)**, **2020 (`65,12%`)**, **2023 (`60,55%`)**, **2012 (`57,87%`)**, **2008 (`57,43%`)**, **2024 (`54,41%`)**; najniższe udziały na lata ożywienia: **2006 (`27,02%`)**, **2017 (`28,00%`)**, **2021 (`28,50%`)**.
- **Rozkład według państw (`2010-2026`):** Najniższy udział spadków: Polska (`26,87%`), Litwa (`31,62%`), Łotwa (`38,60%`); najwyższy: Włochy (`51,42%`), Finlandia (`50,50%`), Niemcy (`49,98%`), Portugalia (`49,90%`).
- **Rozkład według sektorów (`2010-2026`):** Najczęstsze spadki w branżach kurczących się strukturalnie: `C18` poligrafia (`56,67%`), `C14` odzież (`56,47%`), `C15` skóry (`54,01%`), `C19` koks/rafinacja (`50,27%`); najrzadsze w `C26` elektronika (`35,03%`), `C10` spożywcza (`35,71%`), `C21` farmacja (`36,83%`).

---

## 7. Rozszerzenia NACE i przejście na NACE Rev. 2.1

Szczegółowe dane: [`reports/extended_nace_audit.csv`](../reports/extended_nace_audit.csv). Poniższe przekroje nie są mieszane z podstawowym panelem `C10-C33`, lecz stanowią możliwe kierunki rozbudowy:
- **Agregat `C` (*Manufacturing*):** dostępny dla **27/27 państw** w IPI (5 391 obs.) oraz **27/27 państw** w PPI (5 457 obs.).
- **Sekcje `B` (górnictwo), `D` (energia), `B-D`, `E36` i grupy `MIG_*`:** dostępne dla 26-27/27 państw w IPI i PPI (poza `E36` w IPI: 6/27 państw).
- **Kody 3- i 4-cyfrowe (`Cxxx`, `Cxxxx`):** obecne w strukturze Eurostatu, lecz w IPI raportowane jedynie przez **9/27 państw** (3-cyfr.) i **7/27 państw** (4-cyfr.); ponadto DG ECFIN nie publikuje BCS poniżej poziomu 2-cyfrowego.
- **Agregat referencyjny `EU27_2020`:** pełna dostępność 24/24 działów (`4 848` obs. w IPI i `4 848` w PPI w `2010-2026`), odpowiedni jako zewnętrzny punkt odniesienia.
- **Przejście na NACE Rev. 2.1:** Zgodnie z rozporządzeniem (UE) 2023/137 statystyka STS funkcjonuje w latach `2025-2026` w klasyfikacji NACE Rev. 2 (`nace_r2`). Przejście na NACE Rev. 2.1 wraz z rokiem bazowym 2025 zaplanowano na **2028 r.**

---

## 8. Odpowiedzi na 21 pytań audytu

1. **Czy wszystkie potrzebne dane są dostępne?**  
   **Częściowo:** wszystkie typy wskaźników (IPI, PPI, podsektorowe ICI, Production Expectations, Order Books) i wszystkie 24 sektory NACE są dostępne w oficjalnych źródłach UE. Ze względu na wyłączenia małych państw w rozporządzeniu EBS 7 krajów nie publikuje 2-cyfrowego IPI (`CY, EE, HR, LU, MT, SI, SK`), a 6 krajów 2-cyfrowego PPI (`CY, EE, LU, LV, MT, SK`).
2. **Czy dane można pobierać bezpłatnie?**  
   **Tak**, koszt wynosi 0 zł dla wszystkich źródeł (Eurostat i DG ECFIN).
3. **Czy dane można pobierać automatycznie?**  
   **Tak**, zbiory Eurostatu pobierane są przez SDMX 2.1 REST API (`200 OK`), a archiwa DG ECFIN przez automatyczne wykrywanie aktualnego pliku ZIP na stronie `subsector-data_en` z pauzą `1,5 s` i ponowieniami przy `HTTP 429`.
4. **Czy wymagane są klucze API lub rejestracja?**  
   **Nie**, żadne źródło nie wymaga rejestracji, konta ani klucza API.
5. **Czy możemy uwzględnić wszystkie 27 państw UE?**  
   Na poziomie 2-cyfrowych działów `C10-C33` bez imputacji dostępne jest 20 państw w Modelu A, 19 we wspólnym zbiorze oraz **18 państw** w czystym panelu o kompletności >=80% (po wykluczeniu Irlandii `IE`). Wszystkie 27 państw dostępne są wyłącznie na poziomie zagregowanej sekcji `C` (*Manufacturing*).
6. **Czy możemy uwzględnić wszystkie 24 sektory NACE?**  
   **Tak**, wszystkie 24 działy `C10-C33` są obecne w niezbilansowanym panelu (od 7 krajów w `C12` i 11 w `C19` do 16-19 krajów w pozostałych 22 działach).
7. **Dla których sektorów występują największe braki?**  
   Największe braki (głównie przez poufność `@C`) występują w działach: `C12` (tytoń, 19,82% we wspólnym zbiorze), `C19` (koks i rafinacja, 36,76%), `C33` (49,05%), `C30` (52,84%) i `C15` (54,36%).
8. **Dla których państw występują największe braki?**  
   Całkowity brak 2-cyfrowego IPI `I21`: `CY, EE, HR, LU, MT, SI, SK`. Całkowity brak 2-cyfrowego PPI `I21`: `CY, EE, LU, LV, MT, SK`. Wśród pozostałych 19 państw największe braki mają: `IE` (8,25% we wspólnym zbiorze przez `@C` i przerwane BCS po `2023-01`), `FI` (55,88%) oraz `SE` (65,22%).
9. **Od którego roku możemy prowadzić analizę?**  
   Spójny panel wspólny można budować już od **`2005-01`** (kompletność `58,39%`, z buforem opóźnień od `2003-11`) lub od **`2010-01`** (`59,01%`, bufor od `2008-11`).
10. **Czy warto wykorzystać dane sprzed 2010 roku?**  
    **Tak**: (a) rok 2009 jest niezbędny do policzenia opóźnień dla 2010 r.; (b) włączenie okresu `2005-2009` zwiększa próbę o +28,3% bez istotnego spadku kompletności i uczy model na kryzysie `2008-2009`.
11. **Jaki jest najnowszy dostępny miesiąc dla każdego źródła?** (stan na `2026-12-16`)  
    IPI (`sts_inpr_m`): **`2026-10`** (`HU`, `SE`: `2026-09`); PPI (`sts_inpp_m`): **`2026-11`** (`DK`, `HR`, `LT`, pozostałe `2026-10`); BCS (DG ECFIN i `ei_bsin_m_r2`): **`2026-11`**.
12. **Ile rzeczywistych obserwacji uzyskamy?**  
    W oknie `2010-2026`: 86 575 (Model A) i 77 240 (wspólny zbiór). W wybranym panelu `2005-2026` (Wariant 3, 18 państw x 370 par): **95 233 obserwacje** (`h=0`) oraz **95 117** (`h=1`).
13. **Czy możemy zbudować Model A?**  
    **Tak**, dostępne są wszystkie zmienne produkcyjne IPI w obu horyzontach (`h=0` i `h=1`).
14. **Czy możemy zbudować Model B?**  
    **Tak**, oprócz `ppi_yoy` i `industry_confidence` dostępne są również podsektorowe `production_expectations` (`Q5`), `order_books` (`Q2`), `ppi_mom` oraz `industry_confidence_change`.
15. **Czy oba modele można porównać na wspólnym zbiorze?**  
    **Tak**, w finalnym panelu porównanie odbywa się na identycznych obserwacjach (w tym `7 992` obserwacjach testowych `2025-2026` i ok. 46 tys. obserwacjach w 12-letnim Walk-Forward).
16. **Czy możliwe jest zastosowanie niezbilansowanego zbioru panelowego?**  
    **Tak**, regresja logistyczna z efektami stałymi państwa i działu naturalnie obsługuje niezbilansowany panel bez sztucznej imputacji.
17. **Czy dane i kod można publicznie udostępnić na GitHubie?**  
    **Tak**, na licencji **CC BY 4.0** dla przetworzonych danych i wyników modeli (z podaniem atrybucji Eurostat/DG ECFIN) oraz licencji **MIT** dla kodu źródłowego. Surowe pliki `data/raw/` (>100 MB) są wykluczone w `.gitignore`.
18. **Jakie są opóźnienia publikacji poszczególnych wskaźników?**  
    BCS: `T-2` dni (przed końcem miesiąca); PPI: ok. `T+30-35` dni; IPI: ok. `T+40-45` dni.
19. **Jakie są najważniejsze ograniczenia metodologiczne?**  
    Wyłączenie 7 małych państw w 2-cyfr. IPI (EBS), tajemnica statystyczna `@C`, brak historycznych migawek (*real-time vintages*) i re-estymacja filtrów sezonowych `SCA`/`SA`, współliniowość surowych poziomów indeksów (rozwiązana cechami bezwymiarowymi w modelu końcowym) oraz lokalne przerwy BCS (`IE`, `MT`, `EE`).
20. **Czy możliwe jest późniejsze rozszerzenie projektu o bardziej szczegółowe kody NACE?**  
    Technicznie tak, ale tylko dla 7-9 większych państw i bez podsektorowego BCS. Bardziej spójnym kierunkiem rozszerzenia są sekcje `B` i `D` lub odrębny model makro na agregacie `C` dla wszystkich 27 państw.
21. **Czy cały projekt jest wykonalny w zaplanowanym zakresie?**  
    **Tak**, projekt został zrealizowany w oparciu o rzeczywiste dane UE-18 x 24 działy NACE, a jego wyniki przedstawiono w [`docs/FINAL_REPORT.md`](FINAL_REPORT.md).

---

## 9. Przyjęta konfiguracja finalna

| Parametr | Przyjęte rozwiązanie | Uzasadnienie wynikami audytu |
|---|---|---|
| **Liczba państw** | **18 państw UE** (`AT, BE, BG, CZ, DK, FI, FR, EL, ES, NL, LT, DE, PL, PT, RO, SE, HU, IT`) | Wykluczono 7 państw bez 2-cyfr. IPI (EBS), `LV` bez 2-cyfr. PPI oraz `IE` (19/24 `@C` i brak podsekt. BCS od `2023-02`). |
| **Sektory NACE** | **Wszystkie 24 działy (`C10-C33`)**, **370 par państwo-sektor** (Wariant 3, kompletność >= 80%) | Zachowuje wszystkie 24 branże bez imputacji i eliminuje ucięte serie z końcówką przed okresem testowym. |
| **Zakres czasowy** | **`2005-01` do najnowszego dostępnego IPI** (bufor od `2003-11`; Trening `2005-2022`, Walidacja `2023-2024`, Test `2025+`) | Dodaje +28,3% obserwacji i obejmuje kryzys `2008-2009` przy niemal niezmienionej kompletności. |
| **Liczba obserwacji** | **95 233 obs.** (`h=0`) oraz **95 117 obs.** (`h=1`), w tym **7 992 obs. testowe** | Potwierdzone bez wycieku danych w `scripts/build_dataset.py`. |
| **Źródła danych** | `sts_inpr_m` (`CA` dla $Y$ i `ipi_yoy`, `SCA` dla pozostałych cech IPI), `sts_inpp_m` (`NSA I21`), DG ECFIN `industry_subsectors_sa_nace2.zip` oraz kontrolnie `ei_bsin_m_r2` | Najwyższa kompletność (PPI total 72,51%), 99,9988% zgodności `CA` z `PCH_SM`, rzeczywista granulacja podsektorowa BCS (89,3%). |
| **Horyzonty** | **Nowcasting (`h=0`)** (~30 dni przed IPI) oraz **Forecasting (`h=1`)** (~45 dni przed IPI) | Eliminacja wycieku danych wynikającego z różnic w terminach publikacji IPI, PPI i BCS. |
| **Zmienne Modelu A i B** | Cechy bezwymiarowe o niskim VIF (`max VIF = 1,64`): efekt bazy, dynamiki m/m i r/r, trend 3m/6m, zmienność CV 6m + `ppi_yoy`, `ppi_mom`, `ICI`/`Q5`/`Q2` + efekty stałe `country`, `sector`, `month` | Rozwiązanie współliniowości surowych poziomów indeksów (`VIF = 523 -> 1,64`) oraz pełne porównanie Modelu A i B na identycznym zbiorze testowym. |
