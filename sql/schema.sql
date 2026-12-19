-- European Industrial Early Warning System: PostgreSQL Database Schema
-- Target RDBMS: PostgreSQL 15+ (local Postgres, Supabase, Neon)
-- Stores harmonized Eurostat STS (IPI, PPI) and DG ECFIN BCS data,
-- model metadata, and immutable monthly forecast snapshots (vintages).

CREATE SCHEMA IF NOT EXISTS eiews;
SET search_path TO eiews, public;

-- 1. Dimension: EU Countries (Eurostat / DG ECFIN codes + ISO-2 mapping)
CREATE TABLE IF NOT EXISTS dim_countries (
    country_code        CHAR(2) PRIMARY KEY,      -- Eurostat/DG ECFIN code (EL for Greece)
    iso2_code           CHAR(2) NOT NULL UNIQUE,  -- ISO 3166-1 alpha-2 (GR for Greece)
    name_pl             VARCHAR(64) NOT NULL,
    name_en             VARCHAR(64) NOT NULL,
    in_sectoral_panel   BOOLEAN NOT NULL DEFAULT FALSE,
    ebs_reporting_note  TEXT
);

-- 2. Dimension: NACE Rev. 2 Manufacturing Divisions (C10-C33)
CREATE TABLE IF NOT EXISTS dim_sectors (
    sector_code         CHAR(3) PRIMARY KEY,      -- C10..C33
    name_pl             VARCHAR(128) NOT NULL,
    name_en             VARCHAR(128) NOT NULL,
    nace_version        VARCHAR(16) NOT NULL DEFAULT 'NACE Rev. 2'
);

-- 3. Fact: Monthly Harmonized Industrial Indicators & Engineered Features
CREATE TABLE IF NOT EXISTS fact_industrial_panel (
    country_code                        CHAR(2) NOT NULL REFERENCES dim_countries(country_code),
    sector_code                         CHAR(3) NOT NULL REFERENCES dim_sectors(sector_code),
    obs_date                            DATE NOT NULL,        -- First day of calendar month (YYYY-MM-01)
    horizon                             VARCHAR(16) NOT NULL CHECK (horizon IN ('nowcast_h0', 'forecast_h1')),
    split_tag                           VARCHAR(16) NOT NULL CHECK (split_tag IN ('train', 'val', 'test', 'live')),
    y_decline_yoy                       SMALLINT CHECK (y_decline_yoy IN (0, 1)),
    target_ipi_yoy_pct                  DOUBLE PRECISION,
    ipi_carryover_pct                   DOUBLE PRECISION NOT NULL,
    ipi_trend_3m_6m_pct                 DOUBLE PRECISION NOT NULL,
    ipi_mom                             DOUBLE PRECISION NOT NULL,
    ipi_yoy                             DOUBLE PRECISION NOT NULL,
    ipi_cv_6m_pct                       DOUBLE PRECISION NOT NULL,
    ppi_yoy                             DOUBLE PRECISION NOT NULL,
    ppi_mom                             DOUBLE PRECISION NOT NULL,
    industry_confidence                 DOUBLE PRECISION NOT NULL,
    industry_confidence_change          DOUBLE PRECISION NOT NULL,
    production_expectations             DOUBLE PRECISION NOT NULL,
    order_books                         DOUBLE PRECISION NOT NULL,
    country_industry_confidence         DOUBLE PRECISION,
    updated_at_utc                      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (country_code, sector_code, obs_date, horizon)
);

CREATE INDEX IF NOT EXISTS idx_panel_date_horizon
    ON fact_industrial_panel (obs_date, horizon);

-- 4. Model Registry: Tracks Every Trained Version & Calibration Parameters
CREATE TABLE IF NOT EXISTS model_runs (
    run_id                  BIGSERIAL PRIMARY KEY,
    run_timestamp_utc       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model_name              VARCHAR(32) NOT NULL,   -- Model_A, Model_B_Core, Model_B_Full
    horizon                 VARCHAR(16) NOT NULL,   -- nowcast_h0, forecast_h1
    train_start_date        DATE NOT NULL,
    train_end_date          DATE NOT NULL,
    platt_slope_a           DOUBLE PRECISION,
    platt_intercept_b       DOUBLE PRECISION,
    test_roc_auc            DOUBLE PRECISION,
    test_brier_score        DOUBLE PRECISION,
    test_ece_pp             DOUBLE PRECISION,
    implementation_lang     VARCHAR(16) NOT NULL DEFAULT 'Python',
    notes                   TEXT
);

-- 5. Fact: Immutable Forecast & Vintage Alert Log (Prevents Future Vintage Loss!)
CREATE TABLE IF NOT EXISTS fact_early_warning_forecasts (
    forecast_id             BIGSERIAL PRIMARY KEY,
    run_id                  BIGINT NOT NULL REFERENCES model_runs(run_id),
    forecast_origin_date    DATE NOT NULL,          -- Date when forecast was issued
    target_month            DATE NOT NULL,          -- Target month predicted (first day of month)
    country_code            CHAR(2) NOT NULL REFERENCES dim_countries(country_code),
    sector_code             CHAR(3) NOT NULL REFERENCES dim_sectors(sector_code),
    horizon_used            VARCHAR(16) NOT NULL CHECK (horizon_used IN ('nowcast_h0', 'forecast_h1')),
    prob_model_a_pct        NUMERIC(5,2) NOT NULL CHECK (prob_model_a_pct BETWEEN 0 AND 100),
    prob_model_b_pct        NUMERIC(5,2) NOT NULL CHECK (prob_model_b_pct BETWEEN 0 AND 100),
    risk_tier               VARCHAR(32) NOT NULL,
    realized_y_decline      SMALLINT CHECK (realized_y_decline IN (0, 1)), -- Backfilled once Eurostat publishes IPI_t
    UNIQUE (forecast_origin_date, target_month, country_code, sector_code)
);

CREATE INDEX IF NOT EXISTS idx_forecasts_target_country
    ON fact_early_warning_forecasts (target_month, country_code);

-- 6. Sync Audit Log: Records Automated API Refreshes
CREATE TABLE IF NOT EXISTS data_sync_log (
    sync_id                 BIGSERIAL PRIMARY KEY,
    synced_at_utc           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_name             VARCHAR(64) NOT NULL,
    latest_month_observed   CHAR(7) NOT NULL,
    http_status             INTEGER NOT NULL,
    rows_ingested           INTEGER NOT NULL,
    status                  VARCHAR(16) NOT NULL CHECK (status IN ('SUCCESS', 'WARNING', 'FAILED'))
);

-- Slowniki poczatkowe: 18 panstw UE i 24 dzialy NACE Rev. 2
INSERT INTO dim_countries (country_code, iso2_code, name_pl, name_en, in_sectoral_panel) VALUES
('AT', 'AT', 'Austria', 'Austria', TRUE),
('BE', 'BE', 'Belgia', 'Belgium', TRUE),
('BG', 'BG', 'Bułgaria', 'Bulgaria', TRUE),
('CZ', 'CZ', 'Czechy', 'Czechia', TRUE),
('DK', 'DK', 'Dania', 'Denmark', TRUE),
('FI', 'FI', 'Finlandia', 'Finland', TRUE),
('FR', 'FR', 'Francja', 'France', TRUE),
('EL', 'GR', 'Grecja', 'Greece', TRUE),
('ES', 'ES', 'Hiszpania', 'Spain', TRUE),
('NL', 'NL', 'Holandia', 'Netherlands', TRUE),
('LT', 'LT', 'Litwa', 'Lithuania', TRUE),
('DE', 'DE', 'Niemcy', 'Germany', TRUE),
('PL', 'PL', 'Polska', 'Poland', TRUE),
('PT', 'PT', 'Portugalia', 'Portugal', TRUE),
('RO', 'RO', 'Rumunia', 'Romania', TRUE),
('SE', 'SE', 'Szwecja', 'Sweden', TRUE),
('HU', 'HU', 'Węgry', 'Hungary', TRUE),
('IT', 'IT', 'Włochy', 'Italy', TRUE)
ON CONFLICT (country_code) DO NOTHING;

INSERT INTO dim_sectors (sector_code, name_pl, name_en) VALUES
('C10', 'Produkcja artykułów spożywczych', 'Manufacture of food products'),
('C11', 'Produkcja napojów', 'Manufacture of beverages'),
('C12', 'Produkcja wyrobów tytoniowych', 'Manufacture of tobacco products'),
('C13', 'Produkcja wyrobów tekstylnych', 'Manufacture of textiles'),
('C14', 'Produkcja odzieży', 'Manufacture of wearing apparel'),
('C15', 'Produkcja skór i wyrobów skórzanych', 'Manufacture of leather and related products'),
('C16', 'Przemysł drzewny', 'Manufacture of wood and products of wood and cork'),
('C17', 'Produkcja papieru i wyrobów z papieru', 'Manufacture of paper and paper products'),
('C18', 'Poligrafia i reprodukcja zapisanych nośników', 'Printing and reproduction of recorded media'),
('C19', 'Produkcja koksu i produktów rafinacji ropy', 'Manufacture of coke and refined petroleum products'),
('C20', 'Produkcja chemikaliów i wyrobów chemicznych', 'Manufacture of chemicals and chemical products'),
('C21', 'Produkcja wyrobów farmaceutycznych', 'Manufacture of basic pharmaceutical products'),
('C22', 'Produkcja wyrobów z gumy i tworzyw sztucznych', 'Manufacture of rubber and plastic products'),
('C23', 'Produkcja wyrobów z pozostałych surowców niemetalicznych', 'Manufacture of other non-metallic mineral products'),
('C24', 'Produkcja metali', 'Manufacture of basic metals'),
('C25', 'Produkcja metalowych wyrobów gotowych', 'Manufacture of fabricated metal products'),
('C26', 'Produkcja komputerów, wyrobów elektronicznych i optycznych', 'Manufacture of computer, electronic and optical products'),
('C27', 'Produkcja urządzeń elektrycznych', 'Manufacture of electrical equipment'),
('C28', 'Produkcja maszyn i urządzeń', 'Manufacture of machinery and equipment n.e.c.'),
('C29', 'Produkcja pojazdów samochodowych, przyczep i naczep', 'Manufacture of motor vehicles, trailers and semi-trailers'),
('C30', 'Produkcja pozostałego sprzętu transportowego', 'Manufacture of other transport equipment'),
('C31', 'Produkcja mebli', 'Manufacture of furniture'),
('C32', 'Pozostała produkcja wyrobów', 'Other manufacturing'),
('C33', 'Naprawa, konserwacja i instalowanie maszyn i urządzeń', 'Repair and installation of machinery and equipment')
ON CONFLICT (sector_code) DO NOTHING;
