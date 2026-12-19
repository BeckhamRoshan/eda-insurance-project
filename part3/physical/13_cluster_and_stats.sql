CLUSTER ods.contract_benefit USING contract_benefit_pkey;
CLUSTER ods.party_role USING ix_party_role_contract;
CLUSTER analytics.geo_indicator_county USING geo_indicator_county_pkey;

ALTER TABLE ods.claim_y2026  SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.01);
ALTER TABLE ods.quote_2026q4 SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.01);

VACUUM (FREEZE, ANALYZE) ods.claim_y2019, ods.claim_y2020, ods.claim_y2021, ods.claim_y2022, ods.claim_y2023;

ALTER TABLE ods.claim           ALTER COLUMN status        SET STATISTICS 500;
ALTER TABLE ods.claim_diagnosis ALTER COLUMN icd10_category SET STATISTICS 500;

CREATE STATISTICS IF NOT EXISTS st_address_geo (dependencies) ON zip5, county_fips FROM ref.address;

ALTER DATABASE eda SET enable_partitionwise_join = on;
ALTER DATABASE eda SET enable_partitionwise_aggregate = on;

VACUUM ANALYZE;
