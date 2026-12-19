DROP SCHEMA IF EXISTS p2 CASCADE;
CREATE SCHEMA p2;

CREATE TABLE p2.claim (
  claim_number          varchar(20) PRIMARY KEY,
  contract_number       varchar(20) NOT NULL,
  benefit_seq           smallint NOT NULL,
  claimant_party_id     bigint NOT NULL,
  claim_date            date NOT NULL,
  incurred_date         date,
  amount_claimed        numeric(12,2) NOT NULL,
  amount_paid           numeric(12,2),
  status_domain         varchar(20) NOT NULL DEFAULT 'CLAIM',
  status                varchar(20) NOT NULL
);
INSERT INTO p2.claim SELECT claim_number, contract_number, benefit_seq, claimant_party_id, claim_date, incurred_date,
       amount_claimed, amount_paid, status_domain, status FROM ods.claim ORDER BY claim_date, claim_number;

CREATE TABLE p2.claim_diagnosis (
  claim_number          varchar(20) REFERENCES p2.claim,
  diagnosis_seq         smallint,
  icd10_code            varchar(8) NOT NULL,
  icd10_category        varchar(3) NOT NULL,
  is_primary            boolean NOT NULL DEFAULT false,
  PRIMARY KEY (claim_number, diagnosis_seq)
);
INSERT INTO p2.claim_diagnosis SELECT claim_number, diagnosis_seq, icd10_code, icd10_category, is_primary
FROM ods.claim_diagnosis ORDER BY claim_date, claim_number, diagnosis_seq;

CREATE TABLE p2.party AS SELECT party_id, party_type, name, date_of_birth, tax_id_token FROM ods.party ORDER BY party_id;
ALTER TABLE p2.party ADD PRIMARY KEY (party_id);
ALTER TABLE p2.party ADD UNIQUE (tax_id_token);
CREATE TABLE p2.party_address AS SELECT party_id, address_type, start_date, end_date, address_id FROM ods.party_address;
ALTER TABLE p2.party_address ADD PRIMARY KEY (party_id, address_type, start_date);
CREATE TABLE p2.address AS SELECT address_id, line1, line2, city, zip5, county_fips, latitude, longitude FROM ref.address;
ALTER TABLE p2.address ADD PRIMARY KEY (address_id);
CREATE TABLE p2.contract AS SELECT contract_number, plan_product_code, account_id, issue_date, status_domain, status, billing_method FROM ods.contract;
ALTER TABLE p2.contract ADD PRIMARY KEY (contract_number);

CREATE TABLE p2.contract_benefit AS
SELECT contract_number, benefit_seq, rider_product_code, effective_date, termination_date, annual_premium, credit_territory_id
FROM ods.contract_benefit ORDER BY effective_date;
ALTER TABLE p2.contract_benefit ADD PRIMARY KEY (contract_number, benefit_seq);
CREATE TABLE p2.party_role AS
SELECT party_role_id, party_id, contract_number, benefit_seq, role_domain, role, start_date, end_date FROM ods.party_role ORDER BY start_date;
ALTER TABLE p2.party_role ADD PRIMARY KEY (party_role_id);
CREATE TABLE p2.geo_indicator AS
SELECT version_id, measure_id, geo_level, geo_code, period_year, population_group, value, ci_low, ci_high
FROM analytics.geo_indicator ORDER BY random();
ALTER TABLE p2.geo_indicator ADD PRIMARY KEY (version_id, measure_id, geo_level, geo_code, period_year, population_group);
CREATE TABLE p2.quote AS SELECT * FROM ods.quote ORDER BY requested_at;
ALTER TABLE p2.quote ADD PRIMARY KEY (quote_id);

CREATE INDEX ON p2.contract (account_id);
CREATE INDEX ON p2.contract (plan_product_code);
CREATE INDEX ON p2.party_role (party_id);
CREATE INDEX ON p2.party_role (contract_number, benefit_seq);
CREATE INDEX ON p2.claim (contract_number, benefit_seq);
CREATE INDEX ON p2.claim (claimant_party_id);
CREATE INDEX ON p2.claim (claim_date);
CREATE INDEX ON p2.claim_diagnosis (icd10_category);
CREATE INDEX ON p2.address (county_fips);
CREATE INDEX ON p2.geo_indicator (geo_level, geo_code, measure_id);
CREATE INDEX p2_party_role_current ON p2.party_role (contract_number) WHERE end_date IS NULL;
CREATE INDEX ON p2.party_address (address_id);
CREATE INDEX ON p2.quote (prospect_party_id);
VACUUM ANALYZE p2.claim, p2.claim_diagnosis, p2.party, p2.party_address, p2.address,
               p2.contract, p2.contract_benefit, p2.party_role, p2.geo_indicator, p2.quote;
