# Dokumentacja źródeł danych, API i licencji: European Industrial Early Warning System

**Data weryfikacji źródeł (zapytania HTTP/API):** 2026-12-16  
**Skrypt pobierający i walidujący:** [`scripts/audit_data_availability.py`](../scripts/audit_data_availability.py)  
**Koszt pozyskiwania danych:** 0 zł (wyłącznie źródła publiczne, bez rejestracji i kluczy API).

---

## 1. Przegląd zweryfikowanych źródeł danych

Wszystkie źródła zweryfikowano poprzez rzeczywiste zapytania HTTP (status `200 OK`), pobranie plików źródłowych oraz analizę metadanych katalogowych (`eurostat_toc.txt`), JSON-stat 2.0, dokumentów ESMS (`sts_esms.htm`, `ei_bcs_esms.htm`) i stron dystrybucyjnych Komisji Europejskiej (DG ECFIN).

| Rola w projekcie | Oficjalna nazwa źródła | Kod zbioru | Instytucja | Format pobrany | Ostatnia aktualizacja | Najwcześniejszy miesiąc | Najnowszy miesiąc | Liczba wartości (TOC/plik) |
|---|---|---|---|---|---|---|---|---|
| **IPI (podstawowy)** | Production in industry - monthly data | `sts_inpr_m` | Eurostat | SDMX 2.1 TSV (`.tsv.gz`, 26,1 MB) + JSON-stat 2.0 | `2026-12-16 11:00 CET` | `1953-01` | `2026-10` | 12 910 263 |
| **PPI ogółem (główny)** | Producer prices in industry, total - monthly data | `sts_inpp_m` | Eurostat | SDMX 2.1 TSV (`.tsv.gz`, 8,7 MB) + JSON-stat 2.0 | `2026-12-16 11:00 CET` | `1976-01` | `2026-11` | 6 182 101 |
| **PPI rynek krajowy (alternatywa)** | Producer prices in industry, domestic market - monthly data | `sts_inppd_m` | Eurostat | SDMX 2.1 TSV (`.tsv.gz`, 10,1 MB) + JSON-stat 2.0 | `2026-12-16 11:00 CET` | `1975-01` | `2026-11` | 7 317 419 |
| **PPI rynek zagraniczny (alternatywa)** | Producer prices in industry, non domestic market - monthly data | `sts_inppnd_m` | Eurostat | SDMX 2.1 TSV (`.tsv.gz`, 12,9 MB) + JSON-stat 2.0 | `2026-12-16 11:00 CET` | `1962-01` | `2026-11` | 9 189 483 |
| **BCS podsektorowy NACE C10-C33 (główny)** | Business and Consumer Surveys: Industry Subsectors (SA & NSA) | `industry_subsectors_sa_nace2` | KE (DG ECFIN) | ZIP z plikami `.xlsx` (21,9 MB SA; 21,3 MB NSA) | `2026-11-27` (`nace2_ecfin_2611`) | `1985-01` | `2026-11` | 24 arkusze x 503 mies. x 280 kol. |
| **BCS krajowy (makro / kontrolny)** | Industry confidence indicator and survey results - monthly data | `ei_bsin_m_r2` | Eurostat (źródło: DG ECFIN) | SDMX 2.1 TSV (`.tsv.gz`, 0,43 MB) + JSON-stat 2.0 | `2026-11-27 11:00 CET` | `1980-01` | `2026-11` | 256 745 |
| **BCS zagregowany ESI (referencyjny)** | Economic sentiment and confidence indicators by sector - monthly data | `ei_bssi_m_r2` | Eurostat (źródło: DG ECFIN) | JSON-stat 2.0 (metadane) | `2026-11-27 11:00 CET` | `1980-01` | `2026-11` | 143 191 |
| **BCS SDMX API (alternatywny interfejs)** | DG ECFIN Redisstat BCS Data Browser API | `ECFIN` SDMX 2.1 | KE (DG ECFIN) | SDMX 2.1 XML (`dataflow/all`: 186,8 KB, HTTP 200) | `2026-12-15` | Zgodny z BCS | `2026-11` | Katalog dataflow zweryfikowany |

---

## 2. Karty źródeł i zweryfikowane endpointy API

### 2.1. Industrial Production Index: `sts_inpr_m` (Eurostat)

- **Oficjalna nazwa:** *Production in industry - monthly data*
- **Kod zbioru / DOI:** `sts_inpr_m` | `https://doi.org/10.2908/STS_INPR_M`
- **Strona katalogowa:** https://ec.europa.eu/eurostat/databrowser/view/sts_inpr_m/default/table
- **Metadane referencyjne (ESMS):** https://ec.europa.eu/eurostat/cache/metadata/en/sts_esms.htm
- **Zweryfikowane endpointy API (`200 OK`):**
  - Bulk TSV (SDMX 2.1, gzip):  
    `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_inpr_m?format=TSV&compressed=true`
  - Filtrowany JSON-stat 2.0 (Statistics API 1.0):  
    `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sts_inpr_m?unit=I21&s_adj=CA&lang=EN`
  - Struktura SDMX Dataflow:  
    `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/dataflow/ESTAT/STS_INPR_M`
- **Rejestracja / klucz API / zgoda / koszt:** brak / brak / brak / 0 zł.
- **Format danych:** SDMX-ML, SDMX-CSV, TSV (tab-delimited, gzip), JSON-stat 2.0.
- **Wymiary i kody zweryfikowane w pliku:**
  - `freq`: `M` (miesięczna)
  - `indic_bt`: `PRD` (*Production (volume)*)
  - `nace_r2`: 361 kodów (wszystkie 24 działy `C10-C33`, 94 kody 3-cyfrowe `Cxxx`, 188 kodów 4-cyfrowych `Cxxxx`, sekcje `B`, `C`, `D`, `B-D`, `E36` oraz grupy `MIG_*`)
  - `s_adj`: `NSA` (niewyrównane), `CA` (wyrównane kalendarzowo), `SCA` (wyrównane sezonowo i kalendarzowo)
  - `unit`: `I21` (Indeks 2021=100, aktualny rok bazowy), `I15` (2015=100, zakończony przeważnie `2023-12`), `I10` (2010=100, zakończony `2017-12`), `PCH_PRE` (dynamika m/m, wyłącznie `SCA`), `PCH_SM` (dynamika r/r, wyłącznie `CA`)
  - `geo`: 42 jednostki (wszystkie 27 państw UE, `EU27_2020`, `EA19`, `EA20`, `EA21`, `EU28` oraz państwa spoza UE)
- **Częstotliwość aktualizacji:** Baza Eurostatu odświeżana jest 2 razy dziennie (`11:00` i `23:00 CET`); miesięczne komunikaty dla agregatów UE ukazują się ok. `T+45` dni, a dane krajowe na bieżąco po walidacji (termin prawny transmisji EBS: `1 miesiąc + 10 dni kalendarzowych`).
- **Ostatnia aktualizacja danych / struktury:** `16.12.2026` / `03.12.2026`.
- **Zakres czasowy w zbiorze:** `1953-01` do `2026-10` (886 kolumn miesięcznych).

### 2.2. Producer Price Index: `sts_inpp_m` (oraz `sts_inppd_m`, `sts_inppnd_m`)

- **Oficjalna nazwa (podstawowy):** *Producer prices in industry, total - monthly data* (`sts_inpp_m`, DOI: `10.2908/STS_INPP_M`)
- **Zbiory pokrewne:**
  - `sts_inppd_m`: *Producer prices in industry, domestic market - monthly data* (DOI: `10.2908/STS_INPPD_M`)
  - `sts_inppnd_m`: *Producer prices in industry, non domestic market - monthly data* (DOI: `10.2908/STS_INPPND_M`, wskaźniki `PRC_PRR_NDOM`, `PRC_PRR_NDOM_EU`, `PRC_PRR_NDOM_NEU`)
- **Strony katalogowe:**
  - https://ec.europa.eu/eurostat/databrowser/view/sts_inpp_m/default/table
  - https://ec.europa.eu/eurostat/databrowser/view/sts_inppd_m/default/table
  - https://ec.europa.eu/eurostat/databrowser/view/sts_inppnd_m/default/table
- **Zweryfikowane endpointy API (`200 OK`):**
  - `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_inpp_m?format=TSV&compressed=true`
  - `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_inppd_m?format=TSV&compressed=true`
  - `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/sts_inppnd_m?format=TSV&compressed=true`
- **Rejestracja / klucz API / zgoda / koszt:** brak / brak / brak / 0 zł.
- **Wymiary i jednostki:**
  - `freq`: `M`
  - `indic_bt`: `PRC_PRR` (total), `PRC_PRR_DOM` (domestic), `PRC_PRR_NDOM` (non-domestic)
  - `nace_r2`: 359 kodów w `sts_inpp_m` (wszystkie 24 działy `C10-C33`, 93 kody 3-cyfrowe, 188 kodów 4-cyfrowych, sekcje `B`, `C`, `D`, `E36`, `MIG_*`)
  - `s_adj`: wyłącznie `NSA` (indeksy cen producentów w STS nie są wyrównywane sezonowo)
  - `unit`: `I21` (2021=100), `I15`, `I10`, `PCH_PRE`, `PCH_SM`
  - `geo`: 41-42 jednostki (wszystkie 27 państw UE + `EU27_2020`, `EA19-EA21`, `EU28`)
- **Częstotliwość aktualizacji i opóźnienie:** Termin transmisji EBS `1 miesiąc` (`T+30` dni); agregaty UE ok. `T+33-35` dni. Ostatnia aktualizacja: `16.12.2026`.
- **Zakres czasowy w zbiorach:** `sts_inpp_m`: `1976-01` do `2026-11`; `sts_inppd_m`: `1975-01` do `2026-11`; `sts_inppnd_m`: `1962-01` do `2026-11`.
- **Porównanie kompletności (okno `2010-01` do `2026-11`, `I21`, `NSA`, 27x24):**
  - `sts_inpp_m` (ogółem): **72,51%** (95 386 obs., 483 aktywne szeregi, 21/27 państw) - najwyższa kompletność i pełna zgodność z wolumenem produkcji IPI (obejmującym produkcję krajową i eksportową).
  - `sts_inppd_m` (krajowy): **71,34%** (93 838 obs., 479 aktywnych szeregów, 21/27 państw).
  - `sts_inppnd_m` (zagraniczny): **69,01%** (90 777 obs., 468 aktywnych szeregów, 21/27 państw).
- **Alternatywne źródła PPI:** W katalogu Eurostat TOC (`eurostat_toc.txt`) nie istnieje inny zharmonizowany miesięczny zbiór PPI dla działów `C10-C33` dla UE-27 (poza `sts_inpp_m`/`sts_inppd_m`/`sts_inppnd_m` oraz agregatami kwartalnymi i rocznymi). Państwa nieobjęte raportowaniem 2-cyfrowym (`CY, EE, LU, LV, MT, SK`) korzystają z uproszczeń dla małych państw w rozporządzeniu EBS (EU) 2019/2152 (publikują w Eurostacie sekcję `C` z 99,51% kompletnością).

### 2.3. Business and Consumer Surveys: DG ECFIN (podsektorowe NACE C10-C33)

- **Oficjalna nazwa:** *Joint Harmonised EU Programme of Business and Consumer Surveys: Industry Subsector Data (NACE Rev. 2, 2-digit)*
- **Strona główna pobierania:** https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys/download-business-and-consumer-survey-data_en
- **Strona danych podsektorowych:** https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys/download-business-and-consumer-survey-data/subsector-data_en
- **Strona danych zagregowanych (Time series):** https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys/download-business-and-consumer-survey-data/time-series_en
- **Zweryfikowane adresy pobierania (`200 OK`, wydanie `2611`):**
  - Podsektory przemysłu wyrównane sezonowo (SA, główny):  
    `https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/series/nace2_ecfin_2611/industry_subsectors_sa_nace2.zip`  
    (zawiera: `industry_subsectors_sa_m_nace2.xlsx` o rozmiarze 16,6 MB oraz pliki kwartalne `q` i `q8`)
  - Podsektory przemysłu niewyrównane (NSA):  
    `https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/series/nace2_ecfin_2611/industry_subsectors_nsa_nace2.zip`
  - Przemysł ogółem (krajowy SA):  
    `https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/series/nace2_ecfin_2611/industry_total_sa_nace2.zip`
  - Interfejs SDMX 2.1 (Redisstat BCS Data Browser, `200 OK`):  
    - Przeglądarka: https://webgate.ec.europa.eu/ecfin/redisstat/databrowser/explore/all/BCS?lang=en&display=card&sort=category
    - Dataflow API: `https://webgate.ec.europa.eu/ecfin/redisstat/api/dissemination/sdmx/2.1/dataflow/all?detail=allstubs`
  - Przewodnik metodologiczny (User Guide):  
    `https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/methodological_guidelines/bcs_user_guide.pdf`
- **Rejestracja / klucz API / zgoda / koszt:** brak / brak / brak / 0 zł.
- **Automatyzacja URL:** Adres archiwum ZIP zawiera znacznik miesiąca wydania (`nace2_ecfin_YYMM`, np. `nace2_ecfin_2611`). Skrypt `audit_data_availability.py` automatycznie odnajduje aktualny link ze strony `subsector-data_en`, więc nie wymaga ręcznej edycji co miesiąc.
- **Struktura pliku `industry_subsectors_sa_m_nace2.xlsx`:**
  - Arkusze: `Index` (słownik kodów), `INFO` (dziennik rewizji i przerw od 2004 do XI 2026) oraz 24 arkusze działów NACE: `10`, `11`, ..., `33`.
  - Nazewnictwo kolumn: `INDU.<GEO>.<NACE2>.<QUESTION>.<ANSWER>.M`, gdzie:
    - `COF` = *Industrial Confidence Indicator* = `(Q2 - Q4 + Q5) / 3`
    - `1` = *Production trend observed in recent months*
    - `2` = *Assessment of order-book levels* (`order_books`)
    - `3` = *Assessment of export order-book levels*
    - `4` = *Assessment of stocks of finished products*
    - `5` = *Production expectations for the months ahead* (`production_expectations`)
    - `6` = *Selling price expectations for the months ahead*
    - `7` = *Employment expectations for the months ahead*
    - `BS` = saldo wyrównane sezonowo (SA, punkty procentowe); `B` = saldo niewyrównane (NSA).
- **Częstotliwość aktualizacji i zakres:** Miesięczna, publikacja **2 dni robocze przed końcem miesiąca referencyjnego** (wydanie `2026-11` opublikowane `2026-11-27`). Zakres wierszy: `1985-01` do `2026-11` (503 miesiące).

### 2.4. Business and Consumer Surveys: `ei_bsin_m_r2` (Eurostat, poziom krajowy)

- **Oficjalna nazwa:** *Industry confidence indicator and survey results - monthly data*
- **Kod zbioru / DOI:** `ei_bsin_m_r2` | `https://doi.org/10.2908/EI_BSIN_M_R2`
- **Strona katalogowa:** https://ec.europa.eu/eurostat/databrowser/view/ei_bsin_m_r2/default/table
- **Metadane referencyjne (ESMS):** https://ec.europa.eu/eurostat/cache/metadata/en/ei_bcs_esms.htm
- **Zweryfikowany endpoint API (`200 OK`):**  
  `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/ei_bsin_m_r2?format=TSV&compressed=true`
- **Zakres i granulacja:** Wyłącznie poziom krajowy (ogół przemysłu przetwórczego w państwie, bez wymiaru `nace_r2`). Obejmuje wszystkie 27 państw UE (`99,85%` kompletności w `2010-01` do `2026-11`; brakuje jedynie `IT 2020-04` oraz zawieszonej `MT 2026-05..2026-11`).
- **Dostępne wskaźniki (`indic`):** `BS-ICI` (ICI), `BS-IPE` (Production Expectations), `BS-IOB` (Order Books), `BS-IEOB` (Export Order Books), `BS-ISFP` (Stocks), `BS-IPT` (Past Production Trend), `BS-ISPE` (Selling Price Expectations), `BS-IEME` / `BS-IEME-BAL` (Employment Expectations).
- **Zastosowanie w projekcie:** Wariant makroekonomiczny poziomu kraju (zmienna kontrolna Modelu B), oznaczany jawnie prefiksem `country_*`, nigdy jako wskaźnik sektorowy.

---

## 3. Limity zapytań i automatyczna synchronizacja

| Portal | Limity zapytań (rate limits) | Obserwacje z testów | Przydatność do GitHub Actions |
|---|---|---|---|
| **Eurostat Dissemination API (SDMX 2.1 + Statistics API)** | Brak twardego limitu komercyjnego i brak tokenów; obowiązuje polityka *fair use* (generowanie pełnego TSV po stronie serwera trwa ok. 13-55 s). | Wszystkie 5 pełnych zrzutów TSV (`sts_inpr_m`, `sts_inpp_m`, `sts_inppd_m`, `sts_inppnd_m`, `ei_bsin_m_r2`), zapytania JSON-stat i TOC zwróciły `200 OK`. | Bardzo wysoka. Stabilne REST API SDMX 2.1 z kompresją gzip, odpowiednie do aktualizacji 2 razy w miesiącu. |
| **DG ECFIN (`economy-finance.ec.europa.eu` oraz archiwa `ec.europa.eu/economy_finance/...`)** | Serwer WWW stosuje ochronę przed zbyt częstymi zapytaniami (rate limiting). | Przy szybkich zapytaniach bez pauzy serwer zwraca `HTTP 429 Too Many Requests`; z pauzą `1,5 s` i mechanizmem ponowień (backoff) wszystkie pobrania ZIP zwracają `200 OK`. | Wysoka (przy zachowaniu pauzy i dynamicznego wykrywania URL). Jako alternatywę długoterminową można wykorzystać API SDMX 2.1 Redisstat. |

---

## 4. Warunki licencyjne i publikacja na GitHubie

1. **Podstawa prawna i licencja:** Dane **Eurostatu** i **Komisji Europejskiej (DG ECFIN)** podlegają polityce ponownego wykorzystywania Komisji Europejskiej ustanowionej **Decyzją Komisji 2011/833/UE** z dnia 12 grudnia 2011 r., wdrażanej na licencji **Creative Commons Attribution 4.0 International (CC BY 4.0)**.
2. **Dozwolony zakres użycia:** Bezpłatne pobieranie, przetwarzanie, agregowanie oraz publiczne udostępnianie przetworzonych danych i wyników modeli.
3. **Warunki obowiązkowe:**
   - Wskazanie źródła danych (*„Source: Eurostat (`sts_inpr_m`, `sts_inpp_m`, `ei_bsin_m_r2`) and European Commission, DG ECFIN (Business and Consumer Surveys)”*).
   - Zaznaczenie wykonanych przekształceń (dynamiki r/r i m/m, średnie kroczące, zmienna binarna $Y$, prognozy modelu).
4. **Zasady publikacji w repozytorium GitHub:**
   - **Kod źródłowy (Python, R, SQL), dokumentacja, raporty CSV, macierze, wykresy i dashboard HTML:** przeznaczone do publicznego udostępnienia (kod na licencji MIT, z atrybucją CC BY 4.0 dla danych).
   - **Surowe pliki źródłowe (`data/raw/*.tsv.gz`, `*.zip`):** ze względów technicznych (rozmiar powyżej 100 MB) pozostają wykluczone w `.gitignore` i są pobierane odtwarzalnie skryptem z oficjalnych API.
   - **Przetworzone zbiory wynikowe i prognozy dla dashboardu:** publikowane w repozytorium wraz z datą aktualizacji i atrybucją źródła.
