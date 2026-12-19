-- =====================================================================
-- Part IV migration: objects that the end-to-end workflow application
-- and the data-driven module need on top of the Part III physical model.
-- Run after part3/physical/10,14,11,12,13 (see part4/README.md).
-- Idempotent: can be re-run.
-- =====================================================================

-- ---------- 1. Identifier generators for OLTP inserts ----------------
CREATE SEQUENCE IF NOT EXISTS ods.party_id_seq;
SELECT setval('ods.party_id_seq', greatest((SELECT coalesce(max(party_id), 0) FROM ods.party), 1));
CREATE SEQUENCE IF NOT EXISTS ods.quote_id_seq;
SELECT setval('ods.quote_id_seq', greatest((SELECT coalesce(max(quote_id), 0) FROM ods.quote), 1));
CREATE SEQUENCE IF NOT EXISTS ods.contract_no_seq;
SELECT setval('ods.contract_no_seq',
              greatest((SELECT coalesce(max(substr(contract_number, 2)::bigint), 0) FROM ods.contract
                        WHERE contract_number ~ '^P[0-9]+$'), 1));

-- ---------- 2. Rate book: base monthly rate per 1,000 of coverage ----
-- The ML output never replaces the rate book; it only scales it through
-- analytics.rating_factor (territory factor), so actuaries keep control.
CREATE TABLE IF NOT EXISTS ods.product_rate (
  product_code     varchar(20) REFERENCES ods.product,
  age_min          smallint    NOT NULL,
  age_max          smallint    NOT NULL,
  rate_per_1000    numeric(8,4) NOT NULL CHECK (rate_per_1000 > 0),
  effective_date   date        NOT NULL,
  PRIMARY KEY (product_code, age_min, effective_date),
  CHECK (age_max >= age_min)
) WITH (fillfactor = 100);

INSERT INTO ods.product_rate (product_code, age_min, age_max, rate_per_1000, effective_date)
SELECT p.product_code, b.age_min, b.age_max, round(p.base * b.mult, 4), DATE '2026-01-01'
FROM (VALUES ('AH01', 0.45), ('AH02', 0.95), ('AH03', 0.60), ('LIFE01', 0.30), ('LIFE02', 1.40),
             ('AH02R1', 0.35), ('AH02R2', 0.40), ('AH03R1', 0.20)) p(product_code, base)
CROSS JOIN (VALUES (18, 29, 0.70), (30, 39, 0.85), (40, 49, 1.00), (50, 59, 1.45), (60, 64, 2.00), (65, 80, 2.90)) b(age_min, age_max, mult)
ON CONFLICT DO NOTHING;

-- ---------- 3. Business rules used by the underwriting activity ------
-- Rules are data, not code: the business can change thresholds without a
-- release.  The engine (eda_app/workflow.py) evaluates them in priority
-- order; the first DECLINE wins, otherwise any REFER refers the case.
CREATE TABLE IF NOT EXISTS ods.uw_rule (
  rule_code      varchar(30) PRIMARY KEY,
  priority       smallint    NOT NULL,
  applies_to     varchar(20) NOT NULL DEFAULT 'ALL',     -- product_code or ALL
  rule_kind      varchar(20) NOT NULL CHECK (rule_kind IN
                  ('MIN_AGE','MAX_AGE','MAX_COVERAGE','DISCLOSED_CONDITION','COUNTY_ANOMALY','COUNTY_TIER','ACCUMULATION')),
  threshold      numeric,
  outcome        varchar(20) NOT NULL CHECK (outcome IN ('REFER','DECLINE')),
  description    varchar(200) NOT NULL,
  active         boolean     NOT NULL DEFAULT true
);
INSERT INTO ods.uw_rule VALUES
 ('R01_MIN_AGE',        10, 'ALL',  'MIN_AGE',             18,     'DECLINE', 'Applicant must be at least 18 years old', true),
 ('R02_MAX_AGE',        20, 'ALL',  'MAX_AGE',             64,     'REFER',   'Applicants over 64 are reviewed by an underwriter', true),
 ('R03_MAX_COVERAGE',   30, 'ALL',  'MAX_COVERAGE',        150000, 'REFER',   'Any single coverage above 150,000 needs manual review', true),
 ('R04_ACCUMULATION',   40, 'ALL',  'ACCUMULATION',        250000, 'REFER',   'Total in-force + new coverage of the party above 250,000', true),
 ('R05_DISCLOSED_DIAB', 50, 'AH02R1','DISCLOSED_CONDITION', NULL,  'REFER',   'Diabetes care rider with a disclosed existing diabetes diagnosis', true),
 ('R06_DISCLOSED_ANY',  55, 'AH02', 'DISCLOSED_CONDITION', NULL,   'REFER',   'Critical illness plan with any disclosed chronic condition', true),
 ('R07_COUNTY_ANOMALY', 60, 'ALL',  'COUNTY_ANOMALY',      2.5,    'REFER',   'County flagged by M4 (|residual z| >= 2.5): care-management review, not automatic pricing', true),
 ('R08_HIGH_TIER_CI',   70, 'AH02', 'COUNTY_TIER',         NULL,   'REFER',   'Critical illness in a HIGH chronic-burden county (M2 triage)', true)
ON CONFLICT (rule_code) DO NOTHING;

-- ---------- 4. Application details captured by the workflow ----------
ALTER TABLE ods.application ADD COLUMN IF NOT EXISTS disclosed_conditions varchar(60);   -- e.g. 'DIAB,CVD'
ALTER TABLE ods.application ADD COLUMN IF NOT EXISTS tobacco_use          boolean;
ALTER TABLE ods.application ADD COLUMN IF NOT EXISTS rules_fired          varchar(200);
ALTER TABLE ods.quote       ADD COLUMN IF NOT EXISTS rating_factor_effective date;   -- denormalised snapshot

-- ---------- 5. Workflow (process) audit trail ------------------------
-- One row per activity executed in a case.  This is the log that lets the
-- business see who did what, when, under which model version.
CREATE TABLE IF NOT EXISTS ods.workflow_event (
  event_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  occurred_at     timestamptz NOT NULL DEFAULT now(),
  case_type       varchar(20) NOT NULL CHECK (case_type IN ('QUOTE','APPLICATION','CONTRACT','PIPELINE','MODEL')),
  case_id         varchar(40) NOT NULL,
  activity        varchar(40) NOT NULL,
  actor           varchar(60) NOT NULL,
  from_state      varchar(20),
  to_state        varchar(20),
  model_version_id int,
  details         jsonb
);
CREATE INDEX IF NOT EXISTS ix_wf_case ON ods.workflow_event (case_type, case_id, occurred_at);
CREATE INDEX IF NOT EXISTS ix_wf_time_brin ON ods.workflow_event USING brin (occurred_at);

-- ---------- 6. Data-driven module: pipeline runs and model gate ------
CREATE TABLE IF NOT EXISTS analytics.pipeline_run (
  run_id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at        timestamptz NOT NULL DEFAULT now(),
  finished_at       timestamptz,
  trigger_kind      varchar(20) NOT NULL CHECK (trigger_kind IN ('FILE_ARRIVAL','SCHEDULE','MANUAL','DRIFT')),
  trigger_detail    text,
  status            varchar(12) NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING','SUCCEEDED','FAILED','NO_CHANGE','REJECTED')),
  new_version_id    bigint REFERENCES lake.dataset_version,
  candidate_model_id int REFERENCES analytics.model_version,
  champion_model_id  int REFERENCES analytics.model_version,
  gate_result       jsonb,
  log               text
);
ALTER TABLE analytics.model_version ADD COLUMN IF NOT EXISTS promoted_at timestamptz;
ALTER TABLE analytics.model_version ADD COLUMN IF NOT EXISTS champion    boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_champion_per_model
       ON analytics.model_version (model_name) WHERE champion;

-- ---------- 7. Current-factor lookup used at every quote (W6b) -------
-- The PK (product_code, territory_id, effective_date) already supports
-- "latest effective factor <= today" with a backward index scan, LIMIT 1.
CREATE OR REPLACE VIEW analytics.v_current_rating_factor AS
SELECT DISTINCT ON (rf.product_code, rf.territory_id)
       rf.product_code, rf.territory_id, rf.effective_date, rf.factor, rf.model_version_id
FROM analytics.rating_factor rf
WHERE rf.approved AND rf.effective_date <= current_date
ORDER BY rf.product_code, rf.territory_id, rf.effective_date DESC;

-- ---------- 8. Denormalised read model for the operations dashboard --
DROP MATERIALIZED VIEW IF EXISTS analytics.mv_quote_funnel;
CREATE MATERIALIZED VIEW analytics.mv_quote_funnel AS
SELECT date_trunc('month', q.requested_at)::date AS month, q.channel, crs.risk_tier,
       count(*)                                         AS quotes,
       count(*) FILTER (WHERE q.status = 'ACCEPTED')    AS accepted,
       round(avg(q.total_monthly_prem), 2)              AS avg_monthly_prem
FROM ods.quote q
LEFT JOIN analytics.county_risk_score crs
       ON crs.county_fips = q.county_fips
      AND crs.model_version_id = (SELECT model_version_id FROM analytics.model_version
                                  WHERE model_name = 'county_high_chronic_burden' AND champion)
GROUP BY 1, 2, 3;
CREATE UNIQUE INDEX ux_mv_quote_funnel ON analytics.mv_quote_funnel (month, channel, risk_tier) NULLS NOT DISTINCT;

-- ---------- 9. Application role ------------------------------------
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ods TO eda_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ods TO eda_app;
GRANT SELECT ON ALL TABLES IN SCHEMA analytics, ref, lake TO eda_app;

-- ---------- 10. Feature view now reads the LATEST dataset version -------
-- Part III's view used max(value) per measure, which was correct with a single
-- data release.  With ongoing releases each (county, measure) keeps several
-- versions, so the view must pick the newest version_id per measure.
DROP MATERIALIZED VIEW IF EXISTS analytics.mv_county_features CASCADE;
CREATE MATERIALIZED VIEW analytics.mv_county_features AS
WITH latest AS (
  SELECT DISTINCT ON (gi.geo_code, gi.measure_id) gi.geo_code, gi.measure_id, gi.value, gi.version_id
  FROM analytics.geo_indicator gi
  WHERE gi.geo_level = 'COUNTY' AND gi.population_group = 'ALL'
  ORDER BY gi.geo_code, gi.measure_id, gi.period_year DESC, gi.version_id DESC
)
SELECT geo_code AS county_fips,
       max(value) FILTER (WHERE measure_id = 'DIABETES')    AS diabetes,
       max(value) FILTER (WHERE measure_id = 'CHD')         AS chd,
       max(value) FILTER (WHERE measure_id = 'OBESITY')     AS obesity,
       max(value) FILTER (WHERE measure_id = 'COPD')        AS copd,
       max(value) FILTER (WHERE measure_id = 'HIGHCHOL')    AS highchol,
       max(value) FILTER (WHERE measure_id = 'CANCER')      AS cancer,
       max(value) FILTER (WHERE measure_id = 'BPHIGH')      AS bphigh,
       max(value) FILTER (WHERE measure_id = 'CSMOKING')    AS smoking,
       max(value) FILTER (WHERE measure_id = 'LPA')         AS inactivity,
       max(value) FILTER (WHERE measure_id = 'SLEEP')       AS short_sleep,
       max(value) FILTER (WHERE measure_id = 'BINGE')       AS binge,
       max(value) FILTER (WHERE measure_id = 'ACCESS2')     AS uninsured,
       max(value) FILTER (WHERE measure_id = 'CHECKUP')     AS checkup,
       max(value) FILTER (WHERE measure_id = 'FOODINSECU')  AS food_insecurity,
       max(value) FILTER (WHERE measure_id = 'ADULT_SHARE') AS adult_share,
       max(value) FILTER (WHERE measure_id = 'POP_DENSITY') AS pop_density,
       max(value) FILTER (WHERE measure_id = 'UNEMP_RATE')  AS unemployment,
       max(value) FILTER (WHERE measure_id = 'POP_TOTAL')   AS population,
       max(version_id) FILTER (WHERE measure_id = 'DIABETES') AS places_version_id
FROM latest
GROUP BY geo_code
WITH DATA;
CREATE UNIQUE INDEX ux_mv_county_features ON analytics.mv_county_features (county_fips);
