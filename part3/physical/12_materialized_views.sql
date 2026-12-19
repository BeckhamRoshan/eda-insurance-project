DROP MATERIALIZED VIEW IF EXISTS analytics.mv_county_features;
CREATE MATERIALIZED VIEW analytics.mv_county_features AS
SELECT gi.geo_code AS county_fips,
       max(gi.value) FILTER (WHERE gi.measure_id = 'DIABETES')     AS diabetes,
       max(gi.value) FILTER (WHERE gi.measure_id = 'CHD')          AS chd,
       max(gi.value) FILTER (WHERE gi.measure_id = 'OBESITY')      AS obesity,
       max(gi.value) FILTER (WHERE gi.measure_id = 'COPD')         AS copd,
       max(gi.value) FILTER (WHERE gi.measure_id = 'HIGHCHOL')     AS highchol,
       max(gi.value) FILTER (WHERE gi.measure_id = 'CANCER')       AS cancer,
       max(gi.value) FILTER (WHERE gi.measure_id = 'BPHIGH')       AS bphigh,
       max(gi.value) FILTER (WHERE gi.measure_id = 'CSMOKING')     AS smoking,
       max(gi.value) FILTER (WHERE gi.measure_id = 'LPA')          AS inactivity,
       max(gi.value) FILTER (WHERE gi.measure_id = 'SLEEP')        AS short_sleep,
       max(gi.value) FILTER (WHERE gi.measure_id = 'BINGE')        AS binge,
       max(gi.value) FILTER (WHERE gi.measure_id = 'ACCESS2')      AS uninsured,
       max(gi.value) FILTER (WHERE gi.measure_id = 'CHECKUP')      AS checkup,
       max(gi.value) FILTER (WHERE gi.measure_id = 'FOODINSECU')   AS food_insecurity,
       max(gi.value) FILTER (WHERE gi.measure_id = 'ADULT_SHARE')  AS adult_share,
       max(gi.value) FILTER (WHERE gi.measure_id = 'POP_DENSITY')  AS pop_density,
       max(gi.value) FILTER (WHERE gi.measure_id = 'UNEMP_RATE')   AS unemployment,
       max(gi.value) FILTER (WHERE gi.measure_id = 'POP_TOTAL')    AS population
FROM analytics.geo_indicator gi
WHERE gi.geo_level = 'COUNTY' AND gi.population_group = 'ALL'
GROUP BY gi.geo_code
WITH DATA;
CREATE UNIQUE INDEX ux_mv_county_features ON analytics.mv_county_features (county_fips);

DROP MATERIALIZED VIEW IF EXISTS analytics.mv_claims_county_month;
CREATE MATERIALIZED VIEW analytics.mv_claims_county_month AS
SELECT a.county_fips, ic.condition_code,
       date_trunc('month', cl.claim_date)::date AS claim_month,
       count(*)                                 AS claim_count,
       sum(cl.amount_paid)                      AS amount_paid
FROM ods.claim cl
JOIN ods.claim_diagnosis cd ON cd.claim_number = cl.claim_number
                           AND cd.claim_date   = cl.claim_date AND cd.is_primary
JOIN ref.icd10_category ic  ON ic.icd10_category = cd.icd10_category
JOIN ods.party_address pa   ON pa.party_id = cl.claimant_party_id AND pa.address_type = 'HOME' AND pa.end_date IS NULL
JOIN ref.address a          ON a.address_id = pa.address_id
WHERE ic.condition_code IS NOT NULL
GROUP BY 1, 2, 3
WITH DATA;
CREATE UNIQUE INDEX ux_mv_ccm ON analytics.mv_claims_county_month (county_fips, condition_code, claim_month);
CREATE INDEX ix_mv_ccm_month  ON analytics.mv_claims_county_month (claim_month, condition_code);

DROP MATERIALIZED VIEW IF EXISTS analytics.mv_territory_premium;
CREATE MATERIALIZED VIEW analytics.mv_territory_premium AS
SELECT cb.credit_territory_id AS territory_id, p.lob_code,
       count(*) AS benefits_in_force, sum(cb.annual_premium) AS annual_premium
FROM ods.contract_benefit cb
JOIN ods.contract c ON c.contract_number = cb.contract_number AND c.status = 'INFORCE'
JOIN ods.product  p ON p.product_code = coalesce(cb.rider_product_code, c.plan_product_code)
WHERE cb.termination_date IS NULL
GROUP BY 1, 2
WITH DATA;
CREATE UNIQUE INDEX ux_mv_tp ON analytics.mv_territory_premium (territory_id, lob_code);

CREATE OR REPLACE PROCEDURE analytics.refresh_nightly()
LANGUAGE plpgsql AS $$
BEGIN
  REFRESH MATERIALIZED VIEW CONCURRENTLY analytics.mv_claims_county_month;
  REFRESH MATERIALIZED VIEW CONCURRENTLY analytics.mv_territory_premium;
END $$;
