-- Réseau à trois niveaux : sources -> entrepôts -> régions.
PRAGMA foreign_keys = ON;

-- 1. Référentiel ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sku (
    sku         TEXT PRIMARY KEY,
    category    TEXT NOT NULL,
    unit_cost   REAL NOT NULL CHECK (unit_cost > 0),
    weight_kg   REAL NOT NULL CHECK (weight_kg > 0)
);
CREATE TABLE IF NOT EXISTS source (
    source            TEXT PRIMARY KEY,
    city              TEXT NOT NULL,
    lat REAL NOT NULL, lon REAL NOT NULL,
    capacity_kg_week  REAL NOT NULL CHECK (capacity_kg_week >= 0),
    prep_days         REAL NOT NULL CHECK (prep_days >= 0)
);
CREATE TABLE IF NOT EXISTS dc (
    dc                TEXT PRIMARY KEY,
    city              TEXT NOT NULL,
    lat REAL NOT NULL, lon REAL NOT NULL,
    capacity_kg_week  REAL NOT NULL CHECK (capacity_kg_week >= 0),
    handling_cost_kg  REAL NOT NULL CHECK (handling_cost_kg >= 0)
);
CREATE TABLE IF NOT EXISTS region (
    region  TEXT PRIMARY KEY,
    city    TEXT NOT NULL,
    lat REAL NOT NULL, lon REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sourcing (            -- qui peut fournir quoi, à quel prix
    sku            TEXT NOT NULL REFERENCES sku,
    source         TEXT NOT NULL REFERENCES source,
    purchase_cost  REAL NOT NULL CHECK (purchase_cost > 0),
    PRIMARY KEY (sku, source)
);
CREATE TABLE IF NOT EXISTS inbound_lane (        -- source -> entrepôt
    source        TEXT NOT NULL REFERENCES source,
    dc            TEXT NOT NULL REFERENCES dc,
    distance_km   REAL NOT NULL, cost_kg REAL NOT NULL, transit_days REAL NOT NULL,
    PRIMARY KEY (source, dc)
);
CREATE TABLE IF NOT EXISTS outbound_lane (       -- entrepôt -> région
    dc            TEXT NOT NULL REFERENCES dc,
    region        TEXT NOT NULL REFERENCES region,
    distance_km   REAL NOT NULL, cost_kg REAL NOT NULL, transit_days REAL NOT NULL,
    PRIMARY KEY (dc, region)
);

-- 2. Demande ----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ingested_file (
    file_name    TEXT PRIMARY KEY,
    sha256       TEXT NOT NULL,
    first_week   TEXT NOT NULL, last_week TEXT NOT NULL,
    rows         INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS demand (
    sku     TEXT NOT NULL REFERENCES sku,
    region  TEXT NOT NULL REFERENCES region,
    week    TEXT NOT NULL,                       -- premier jour de la semaine (samedi)
    units   INTEGER NOT NULL CHECK (units >= 0),
    PRIMARY KEY (sku, region, week)
);

-- 3. Résultats, conservés pour chaque exécution -------------------------------
CREATE TABLE IF NOT EXISTS run (
    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    executed_at   TEXT NOT NULL,
    as_of_week    TEXT NOT NULL,                 -- dernière semaine de demande connue
    results_hash  TEXT NOT NULL,                 -- empreinte : mêmes données => même empreinte
    config_json   TEXT NOT NULL,
    summary_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast (
    run_id INTEGER NOT NULL REFERENCES run, sku TEXT NOT NULL REFERENCES sku,
    region TEXT NOT NULL REFERENCES region, week TEXT NOT NULL,
    method TEXT NOT NULL, units REAL NOT NULL,
    PRIMARY KEY (run_id, sku, region, week)
);
CREATE TABLE IF NOT EXISTS policy (
    run_id INTEGER NOT NULL REFERENCES run, sku TEXT NOT NULL REFERENCES sku,
    region TEXT NOT NULL REFERENCES region,
    method TEXT NOT NULL, weekly_forecast REAL NOT NULL, lead_weeks INTEGER NOT NULL,
    sigma REAL NOT NULL, safety_stock REAL NOT NULL, reorder_point REAL NOT NULL,
    eoq INTEGER NOT NULL, on_hand REAL NOT NULL, in_transit REAL NOT NULL,
    planned_order INTEGER NOT NULL,
    PRIMARY KEY (run_id, sku, region)
);
CREATE TABLE IF NOT EXISTS inbound_flow (
    run_id INTEGER NOT NULL REFERENCES run, sku TEXT NOT NULL, source TEXT NOT NULL,
    dc TEXT NOT NULL REFERENCES dc, units REAL NOT NULL CHECK (units >= 0),
    PRIMARY KEY (run_id, sku, source, dc),
    FOREIGN KEY (sku, source) REFERENCES sourcing      -- interdit un fournisseur non autorisé
);
CREATE TABLE IF NOT EXISTS outbound_flow (
    run_id INTEGER NOT NULL REFERENCES run, sku TEXT NOT NULL REFERENCES sku,
    dc TEXT NOT NULL REFERENCES dc, region TEXT NOT NULL REFERENCES region,
    units REAL NOT NULL CHECK (units >= 0),
    PRIMARY KEY (run_id, sku, dc, region)
);

-- 4. Vues ---------------------------------------------------------------------
-- Classement ABC sur les 52 dernières semaines (valeur vendue cumulée).
DROP VIEW IF EXISTS v_sku_value;
CREATE VIEW v_sku_value AS
WITH v AS (
    SELECT d.sku, SUM(d.units * s.unit_cost) AS value
    FROM demand d JOIN sku s USING (sku)
    WHERE d.week > (SELECT date(MAX(week), '-364 days') FROM demand)
    GROUP BY d.sku
)
SELECT sku, value,
       (SUM(value) OVER (ORDER BY value DESC, sku) - value) / SUM(value) OVER () AS share_before
FROM v;

-- Coût du plan recalculé à partir des flux, sans passer par le solveur.
DROP VIEW IF EXISTS v_run_cost;
CREATE VIEW v_run_cost AS
WITH cheapest AS (SELECT sku, MIN(purchase_cost) AS c FROM sourcing GROUP BY sku),
inb AS (
    SELECT f.run_id, SUM(f.units * s.weight_kg * l.cost_kg) AS inbound,
           SUM(f.units * s.weight_kg * d.handling_cost_kg) AS handling,
           SUM(f.units * (p.purchase_cost - c.c)) AS purchase_premium
    FROM inbound_flow f JOIN sku s USING (sku) JOIN inbound_lane l USING (source, dc)
    JOIN dc d USING (dc) JOIN sourcing p USING (sku, source) JOIN cheapest c USING (sku)
    GROUP BY f.run_id
), outb AS (
    SELECT f.run_id, SUM(f.units * s.weight_kg * l.cost_kg) AS outbound
    FROM outbound_flow f JOIN sku s USING (sku) JOIN outbound_lane l USING (dc, region)
    GROUP BY f.run_id
)
SELECT run_id, purchase_premium, inbound, handling, outbound,
       purchase_premium + inbound + handling + outbound AS total
FROM inb JOIN outb USING (run_id);

-- Ce qui avait été prévu, comparé à ce qui s'est vendu ensuite.
DROP VIEW IF EXISTS v_forecast_tracking;
CREATE VIEW v_forecast_tracking AS
SELECT f.run_id, COUNT(DISTINCT f.week) AS weeks, SUM(d.units) AS actual, SUM(f.units) AS forecast,
       SUM(ABS(d.units - f.units)) / SUM(d.units) AS wape,
       SUM(f.units - d.units) / SUM(d.units) AS bias
FROM forecast f JOIN demand d USING (sku, region, week)
GROUP BY f.run_id;
