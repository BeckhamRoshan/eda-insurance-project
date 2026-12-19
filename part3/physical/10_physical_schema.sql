CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;

DROP SCHEMA IF EXISTS analytics, lake, ods, ref CASCADE;
CREATE SCHEMA ref; CREATE SCHEMA ods; CREATE SCHEMA lake; CREATE SCHEMA analytics;

CREATE TABLE ref.company (
  company_code      varchar(10) PRIMARY KEY,
  company_name      varchar(120) NOT NULL
) WITH (fillfactor = 100);
CREATE TABLE ref.line_of_business (
  lob_code          varchar(10) PRIMARY KEY,
  description       varchar(80) NOT NULL
) WITH (fillfactor = 100);
CREATE TABLE ref.role_code (
  role_domain       varchar(20),
  role_code         varchar(20),
  description       varchar(80) NOT NULL,
  PRIMARY KEY (role_domain, role_code)
) WITH (fillfactor = 100);
CREATE TABLE ref.status_code (
  status_domain     varchar(20),
  status_code       varchar(20),
  description       varchar(80) NOT NULL,
  PRIMARY KEY (status_domain, status_code)
) WITH (fillfactor = 100);

CREATE TABLE ref.state (
  state_fips        char(2) PRIMARY KEY,
  state_code        char(2) NOT NULL UNIQUE,
  state_name        varchar(60) NOT NULL
) WITH (fillfactor = 100);
CREATE TABLE ref.county (
  county_fips       char(5) PRIMARY KEY,
  state_fips        char(2) NOT NULL REFERENCES ref.state,
  land_area_sqmi    numeric(10,2),
  county_name       varchar(80) NOT NULL
) WITH (fillfactor = 100);
CREATE TABLE ref.zip_code (
  zip5              char(5) PRIMARY KEY,
  state_fips        char(2) NOT NULL REFERENCES ref.state,
  primary_city      varchar(60)
) WITH (fillfactor = 100);
CREATE TABLE ref.zip_county (
  zip5              char(5) REFERENCES ref.zip_code,
  county_fips       char(5) REFERENCES ref.county,
  res_ratio         numeric(7,6) NOT NULL CHECK (res_ratio BETWEEN 0 AND 1),
  PRIMARY KEY (zip5, county_fips)
) WITH (fillfactor = 100);

CREATE TABLE ref.address (
  address_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  latitude          numeric(9,6),
  longitude         numeric(9,6),
  zip5              char(5) NOT NULL REFERENCES ref.zip_code,
  county_fips       char(5) REFERENCES ref.county,
  line1             varchar(120) NOT NULL,
  line2             varchar(120),
  city              varchar(60) NOT NULL
) WITH (fillfactor = 100);

CREATE TABLE ref.chronic_condition (
  condition_code    varchar(10) PRIMARY KEY,
  condition_name    varchar(60) NOT NULL
) WITH (fillfactor = 100);
CREATE TABLE ref.icd10_category (
  icd10_category    varchar(3) PRIMARY KEY,
  description       varchar(120) NOT NULL,
  condition_code    varchar(10) REFERENCES ref.chronic_condition
) WITH (fillfactor = 100);

CREATE TABLE ods.account (
  account_id             bigint PRIMARY KEY,
  location_address_id    bigint NOT NULL REFERENCES ref.address,
  gm_master_account_id   bigint REFERENCES ods.account,
  flex_master_account_id bigint REFERENCES ods.account,
  employee_count         int CHECK (employee_count >= 0),
  company_code           varchar(10) NOT NULL REFERENCES ref.company,
  account_name           varchar(120) NOT NULL,
  status_domain          varchar(20) NOT NULL DEFAULT 'ACCOUNT' CHECK (status_domain = 'ACCOUNT'),
  activity_status        varchar(20) NOT NULL,
  naics_code             varchar(6),
  FOREIGN KEY (status_domain, activity_status) REFERENCES ref.status_code,
  UNIQUE (company_code, account_name, location_address_id),
  CHECK (gm_master_account_id   IS DISTINCT FROM account_id),
  CHECK (flex_master_account_id IS DISTINCT FROM account_id)
) WITH (fillfactor = 90);

CREATE TABLE ods.account_alias (
  account_id            bigint NOT NULL REFERENCES ods.account,
  alias_source          varchar(20),
  alias_id              varchar(30),
  alias_name            varchar(120),
  consolidation_reason  varchar(200),
  review_status         varchar(20) NOT NULL,
  status_domain         varchar(20) NOT NULL DEFAULT 'ALIAS_REVIEW' CHECK (status_domain = 'ALIAS_REVIEW'),
  FOREIGN KEY (status_domain, review_status) REFERENCES ref.status_code,
  PRIMARY KEY (alias_source, alias_id)
);

CREATE TABLE ods.billing_account (
  billing_account_id    bigint PRIMARY KEY,
  billing_address_id    bigint NOT NULL REFERENCES ref.address,
  billing_name          varchar(120) NOT NULL
);

CREATE TABLE ods.account_billing (
  account_id            bigint REFERENCES ods.account,
  billing_account_id    bigint REFERENCES ods.billing_account,
  start_date            date,
  end_date              date,
  lob_code              varchar(10) REFERENCES ref.line_of_business,
  employee_class        varchar(30),
  payer_type            varchar(20) NOT NULL CHECK (payer_type IN ('EMPLOYER','EMPLOYEE','SHARED')),
  PRIMARY KEY (account_id, billing_account_id, lob_code, employee_class, start_date),
  CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.party (
  party_id              bigint PRIMARY KEY,
  date_of_birth         date,
  party_type            varchar(10) NOT NULL CHECK (party_type IN ('PERSON','TRUST','ORG')),
  name                  varchar(120) NOT NULL,
  tax_id_token          varchar(64) UNIQUE,
  CHECK (party_type = 'PERSON' OR date_of_birth IS NULL)
) WITH (fillfactor = 90);

CREATE TABLE ods.party_address (
  party_id              bigint REFERENCES ods.party,
  address_id            bigint NOT NULL REFERENCES ref.address,
  start_date            date,
  end_date              date,
  address_type          varchar(10) CHECK (address_type IN ('HOME','MAIL','WORK')),
  PRIMARY KEY (party_id, address_type, start_date),
  CHECK (end_date IS NULL OR end_date >= start_date)
) WITH (fillfactor = 90);

CREATE TABLE ods.account_admin (
  account_id            bigint REFERENCES ods.account,
  party_id              bigint REFERENCES ods.party,
  start_date            date NOT NULL,
  end_date              date,
  role_domain           varchar(20) DEFAULT 'ADMIN_ROLE' CHECK (role_domain = 'ADMIN_ROLE'),
  admin_role            varchar(20),
  lob_code              varchar(10) REFERENCES ref.line_of_business,
  FOREIGN KEY (role_domain, admin_role) REFERENCES ref.role_code,
  PRIMARY KEY (account_id, party_id, admin_role, lob_code),
  CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.account_member (
  account_id            bigint REFERENCES ods.account,
  party_id              bigint REFERENCES ods.party,
  start_date            date,
  end_date              date,
  department            varchar(60),
  PRIMARY KEY (account_id, party_id, start_date),
  CHECK (end_date IS NULL OR end_date >= start_date)
) WITH (fillfactor = 90);

CREATE TABLE ods.party_relation (
  party_id              bigint REFERENCES ods.party,
  related_party_id      bigint REFERENCES ods.party,
  start_date            date,
  end_date              date,
  role_domain           varchar(20) DEFAULT 'RELATION' CHECK (role_domain = 'RELATION'),
  relation_type         varchar(20),
  FOREIGN KEY (role_domain, relation_type) REFERENCES ref.role_code,
  PRIMARY KEY (party_id, related_party_id, relation_type),
  CHECK (party_id <> related_party_id),
  CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE ods.associate (
  associate_id          bigint PRIMARY KEY,
  recruited_by_id       bigint REFERENCES ods.associate,
  broker_id             bigint REFERENCES ods.associate,
  date_of_birth         date,
  tenure_date           date,
  name                  varchar(120) NOT NULL,
  CHECK (recruited_by_id IS DISTINCT FROM associate_id)
);

CREATE TABLE ods.license (
  associate_id          bigint NOT NULL REFERENCES ods.associate,
  issue_date            date NOT NULL,
  expiration_date       date,
  state_fips            char(2) REFERENCES ref.state,
  license_number        varchar(30),
  lob_code              varchar(10) REFERENCES ref.line_of_business,
  PRIMARY KEY (state_fips, license_number, lob_code),
  CHECK (expiration_date IS NULL OR expiration_date > issue_date)
);

CREATE TABLE ods.sales_territory (
  territory_id          bigint PRIMARY KEY,
  parent_territory_id   bigint REFERENCES ods.sales_territory,
  name                  varchar(80) NOT NULL,
  level                 varchar(10) NOT NULL CHECK (level IN ('DISTRICT','REGION','STATE','TERRITORY'))
) WITH (fillfactor = 100);

CREATE TABLE ods.territory_county (
  territory_id          bigint REFERENCES ods.sales_territory,
  county_fips           char(5) REFERENCES ref.county,
  PRIMARY KEY (territory_id, county_fips)
) WITH (fillfactor = 100);

CREATE TABLE ods.writing_number (
  associate_id          bigint NOT NULL REFERENCES ods.associate,
  issue_date            date NOT NULL,
  company_code          varchar(10) REFERENCES ref.company,
  writing_number        varchar(20),
  PRIMARY KEY (company_code, writing_number)
);
CREATE TABLE ods.sitcode (
  sitcode_id            bigint PRIMARY KEY,
  upline_sitcode_id     bigint REFERENCES ods.sitcode,
  home_territory_id     bigint NOT NULL REFERENCES ods.sales_territory,
  issue_date            date NOT NULL,
  is_primary_chain      boolean NOT NULL DEFAULT false,
  company_code          varchar(10) NOT NULL,
  writing_number        varchar(20) NOT NULL,
  sit_code              varchar(10) NOT NULL,
  level                 varchar(10),
  FOREIGN KEY (company_code, writing_number) REFERENCES ods.writing_number,
  UNIQUE (company_code, writing_number, sit_code),
  CHECK (upline_sitcode_id IS DISTINCT FROM sitcode_id)
);

CREATE TABLE ods.account_assignment (
  account_id            bigint REFERENCES ods.account,
  sitcode_id            bigint REFERENCES ods.sitcode,
  start_date            date,
  stop_date             date,
  role_domain           varchar(20) DEFAULT 'ASSIGN_ROLE' CHECK (role_domain = 'ASSIGN_ROLE'),
  role                  varchar(20),
  FOREIGN KEY (role_domain, role) REFERENCES ref.role_code,
  PRIMARY KEY (account_id, sitcode_id, role, start_date),
  CHECK (stop_date IS NULL OR stop_date >= start_date)
);

CREATE TABLE ods.commission_beneficiary (
  associate_id          bigint REFERENCES ods.associate,
  party_id              bigint REFERENCES ods.party,
  start_date            date,
  end_date              date,
  split_percentage      numeric(5,2) NOT NULL CHECK (split_percentage > 0 AND split_percentage <= 100),
  reason                varchar(200),
  PRIMARY KEY (associate_id, party_id, start_date)
);

CREATE TABLE ods.product (
  product_code          varchar(20) PRIMARY KEY,
  name                  varchar(120) NOT NULL,
  lob_code              varchar(10) NOT NULL REFERENCES ref.line_of_business,
  product_type          varchar(5) NOT NULL CHECK (product_type IN ('PLAN','RIDER')),
  plan_product_code     varchar(20) REFERENCES ods.product,
  CHECK ((product_type = 'RIDER') = (plan_product_code IS NOT NULL))
) WITH (fillfactor = 100);

CREATE TABLE ods.product_condition (
  product_code          varchar(20) REFERENCES ods.product,
  condition_code        varchar(10) REFERENCES ref.chronic_condition,
  PRIMARY KEY (product_code, condition_code)
) WITH (fillfactor = 100);

CREATE TABLE ods.contract (
  account_id            bigint REFERENCES ods.account,
  issue_date            date NOT NULL,
  contract_number       varchar(20) PRIMARY KEY,
  plan_product_code     varchar(20) NOT NULL REFERENCES ods.product,
  status_domain         varchar(20) NOT NULL DEFAULT 'CONTRACT' CHECK (status_domain = 'CONTRACT'),
  status                varchar(20) NOT NULL,
  billing_method        varchar(20) CHECK (billing_method IN ('PAYROLL','DIRECT','EFT')),
  FOREIGN KEY (status_domain, status) REFERENCES ref.status_code
) WITH (fillfactor = 90);

CREATE TABLE ods.contract_benefit (
  credit_territory_id   bigint NOT NULL REFERENCES ods.sales_territory,
  effective_date        date NOT NULL,
  termination_date      date,
  annual_premium        numeric(12,2) NOT NULL CHECK (annual_premium >= 0),
  benefit_seq           smallint,
  contract_number       varchar(20) REFERENCES ods.contract ON DELETE CASCADE,
  rider_product_code    varchar(20) REFERENCES ods.product,
  PRIMARY KEY (contract_number, benefit_seq),
  CHECK (termination_date IS NULL OR termination_date >= effective_date)
) WITH (fillfactor = 90);

CREATE TABLE ods.party_role (
  party_role_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  party_id              bigint NOT NULL REFERENCES ods.party,
  start_date            date NOT NULL,
  end_date              date,
  benefit_seq           smallint,
  contract_number       varchar(20) NOT NULL REFERENCES ods.contract,
  role_domain           varchar(20) NOT NULL DEFAULT 'PARTY_ROLE' CHECK (role_domain = 'PARTY_ROLE'),
  role                  varchar(20) NOT NULL,
  FOREIGN KEY (role_domain, role) REFERENCES ref.role_code,
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES ods.contract_benefit,
  UNIQUE NULLS NOT DISTINCT (party_id, contract_number, benefit_seq, role, start_date),
  CHECK (end_date IS NULL OR end_date >= start_date)
) WITH (fillfactor = 90);

CREATE TABLE ods.benefit_agent (
  sitcode_id            bigint REFERENCES ods.sitcode,
  start_date            date,
  end_date              date,
  commission_rate       numeric(5,4) CHECK (commission_rate BETWEEN 0 AND 1),
  benefit_seq           smallint,
  contract_number       varchar(20),
  role_domain           varchar(20) DEFAULT 'AGENT_ROLE' CHECK (role_domain = 'AGENT_ROLE'),
  agent_role            varchar(20),
  FOREIGN KEY (role_domain, agent_role) REFERENCES ref.role_code,
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES ods.contract_benefit ON DELETE CASCADE,
  PRIMARY KEY (contract_number, benefit_seq, sitcode_id, agent_role, start_date)
);

CREATE TABLE ods.claim (
  claimant_party_id     bigint NOT NULL REFERENCES ods.party,
  claim_date            date NOT NULL,
  incurred_date         date,
  amount_claimed        numeric(12,2) NOT NULL CHECK (amount_claimed >= 0),
  amount_paid           numeric(12,2) CHECK (amount_paid >= 0),
  benefit_seq           smallint NOT NULL,
  claim_number          varchar(20) NOT NULL,
  contract_number       varchar(20) NOT NULL,
  status_domain         varchar(20) NOT NULL DEFAULT 'CLAIM' CHECK (status_domain = 'CLAIM'),
  status                varchar(20) NOT NULL,
  PRIMARY KEY (claim_number, claim_date),
  FOREIGN KEY (status_domain, status) REFERENCES ref.status_code,
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES ods.contract_benefit
) PARTITION BY RANGE (claim_date);

CREATE TABLE ods.claim_diagnosis (
  claim_date            date NOT NULL,
  diagnosis_seq         smallint,
  is_primary            boolean NOT NULL DEFAULT false,
  claim_number          varchar(20) NOT NULL,
  icd10_code            varchar(8) NOT NULL,
  icd10_category        varchar(3) NOT NULL REFERENCES ref.icd10_category,
  PRIMARY KEY (claim_number, claim_date, diagnosis_seq),
  FOREIGN KEY (claim_number, claim_date) REFERENCES ods.claim ON DELETE CASCADE,
  CHECK (left(icd10_code, 3) = icd10_category)
) PARTITION BY RANGE (claim_date);

DO $$
DECLARE y int;
BEGIN
  FOR y IN 2019..2027 LOOP
    EXECUTE format('CREATE TABLE ods.claim_y%s PARTITION OF ods.claim
                    FOR VALUES FROM (%L) TO (%L) WITH (fillfactor = 95)',
                   y, make_date(y,1,1), make_date(y+1,1,1));
    EXECUTE format('CREATE TABLE ods.claim_diagnosis_y%s PARTITION OF ods.claim_diagnosis
                    FOR VALUES FROM (%L) TO (%L) WITH (fillfactor = 100)',
                   y, make_date(y,1,1), make_date(y+1,1,1));
  END LOOP;
END $$;
CREATE TABLE ods.claim_default           PARTITION OF ods.claim           DEFAULT;
CREATE TABLE ods.claim_diagnosis_default PARTITION OF ods.claim_diagnosis DEFAULT;
CREATE SEQUENCE ods.claim_number_seq START 100000001;

CREATE TABLE ods.quote (
  quote_id           bigint       NOT NULL,
  requested_at       timestamptz  NOT NULL,
  prospect_party_id  bigint       NOT NULL REFERENCES ods.party,
  account_id         bigint       REFERENCES ods.account,
  sitcode_id         bigint       REFERENCES ods.sitcode,
  territory_id       bigint       REFERENCES ods.sales_territory,
  model_version_id   int,
  valid_until        date         NOT NULL,
  total_monthly_prem numeric(10,2),
  county_fips        char(5)      NOT NULL REFERENCES ref.county,
  status_domain      varchar(20)  NOT NULL DEFAULT 'QUOTE' CHECK (status_domain = 'QUOTE'),
  status             varchar(20)  NOT NULL,
  channel            varchar(10)  NOT NULL CHECK (channel IN ('WEB','AGENT','EMPLOYER')),
  FOREIGN KEY (status_domain, status) REFERENCES ref.status_code,
  PRIMARY KEY (quote_id, requested_at)
) PARTITION BY RANGE (requested_at);

DO $$
DECLARE d date := DATE '2025-01-01';
BEGIN
  WHILE d < DATE '2027-07-01' LOOP
    EXECUTE format('CREATE TABLE ods.quote_%s PARTITION OF ods.quote FOR VALUES FROM (%L) TO (%L)',
                   to_char(d,'YYYY"q"Q'), d, (d + interval '3 months')::date);
    d := (d + interval '3 months')::date;
  END LOOP;
END $$;
CREATE TABLE ods.quote_default PARTITION OF ods.quote DEFAULT;

CREATE TABLE ods.quote_line (
  quote_id         bigint        NOT NULL,
  requested_at     timestamptz   NOT NULL,
  coverage_amount  numeric(12,2) NOT NULL,
  base_rate        numeric(10,2) NOT NULL,
  rating_factor    numeric(6,4)  NOT NULL DEFAULT 1,
  monthly_premium  numeric(10,2) NOT NULL,
  line_no          smallint      NOT NULL,
  insured_role     varchar(20)   NOT NULL,
  product_code     varchar(20)   NOT NULL REFERENCES ods.product,
  PRIMARY KEY (quote_id, requested_at, line_no),
  FOREIGN KEY (quote_id, requested_at) REFERENCES ods.quote
) PARTITION BY RANGE (requested_at);

DO $$
DECLARE d date := DATE '2025-01-01';
BEGIN
  WHILE d < DATE '2027-07-01' LOOP
    EXECUTE format('CREATE TABLE ods.quote_line_%s PARTITION OF ods.quote_line FOR VALUES FROM (%L) TO (%L)',
                   to_char(d,'YYYY"q"Q'), d, (d + interval '3 months')::date);
    d := (d + interval '3 months')::date;
  END LOOP;
END $$;
CREATE TABLE ods.quote_line_default PARTITION OF ods.quote_line DEFAULT;

CREATE TABLE ods.application (
  application_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  quote_id           bigint      NOT NULL,
  quote_requested_at timestamptz NOT NULL,
  submitted_at       timestamptz NOT NULL,
  decided_at         timestamptz,
  decided_by         bigint      REFERENCES ods.party,
  contract_number    varchar(20) REFERENCES ods.contract,
  status_domain      varchar(20) NOT NULL DEFAULT 'APPLICATION' CHECK (status_domain = 'APPLICATION'),
  uw_decision        varchar(20),
  decision_reason    varchar(200),
  FOREIGN KEY (status_domain, uw_decision) REFERENCES ref.status_code,
  FOREIGN KEY (quote_id, quote_requested_at) REFERENCES ods.quote,
  UNIQUE (quote_id, quote_requested_at)
) WITH (fillfactor = 85);

CREATE TABLE lake.data_source (
  source_id             int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  publisher             varchar(80) NOT NULL,
  source_name           varchar(120) NOT NULL UNIQUE,
  landing_url           text NOT NULL,
  license               varchar(80),
  access_method         varchar(20) CHECK (access_method IN ('API','BULK_FILE','MANUAL','INTERNAL'))
) WITH (fillfactor = 100);
CREATE TABLE lake.data_asset (
  asset_id              int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_id             int NOT NULL REFERENCES lake.data_source,
  asset_name            varchar(120) NOT NULL,
  zone                  varchar(10) NOT NULL CHECK (zone IN ('RAW','CLEANED','CURATED')),
  data_form             varchar(15) NOT NULL CHECK (data_form IN ('STRUCTURED','SEMI_STRUCTURED','UNSTRUCTURED')),
  file_format           varchar(10) NOT NULL,
  storage_path          text NOT NULL,
  geo_grain             varchar(10) CHECK (geo_grain IN ('NATION','STATE','COUNTY','ZIP','TRACT','NONE')),
  refresh_frequency     varchar(15),
  classification        varchar(15) NOT NULL DEFAULT 'PUBLIC'
                        CHECK (classification IN ('PUBLIC','INTERNAL','CONFIDENTIAL','PHI')),
  steward               varchar(80),
  UNIQUE (source_id, asset_name, zone)
) WITH (fillfactor = 100);
CREATE TABLE lake.dataset_version (
  version_id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asset_id              int NOT NULL REFERENCES lake.data_asset,
  ingested_at           timestamptz NOT NULL DEFAULT now(),
  period_start          date,
  period_end            date,
  row_count             bigint,
  sha256                char(64),
  storage_path          text NOT NULL,
  UNIQUE (asset_id, sha256)
);
CREATE TABLE lake.lineage (
  parent_version_id     bigint REFERENCES lake.dataset_version,
  child_version_id      bigint REFERENCES lake.dataset_version,
  transform_name        varchar(120) NOT NULL,
  PRIMARY KEY (parent_version_id, child_version_id),
  CHECK (parent_version_id <> child_version_id)
);
CREATE TABLE lake.dq_result (
  version_id            bigint REFERENCES lake.dataset_version,
  rule_name             varchar(80),
  checked_at            timestamptz NOT NULL DEFAULT now(),
  passed                boolean NOT NULL,
  metric_value          numeric,
  PRIMARY KEY (version_id, rule_name, checked_at)
);

CREATE TABLE lake.document (
  document_id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asset_id              int REFERENCES lake.data_asset,
  created_at            timestamptz NOT NULL DEFAULT now(),
  retain_until          date,
  document_type         varchar(20) NOT NULL CHECK (document_type IN
                         ('CLAIM_NOTE','CLAIM_IMAGE','UNDERWRITING','POLICY_PDF','HEALTH_REPORT','CORRESPONDENCE')),
  sha256                char(64) NOT NULL,
  classification        varchar(15) NOT NULL CHECK (classification IN ('PUBLIC','INTERNAL','CONFIDENTIAL','PHI')),
  mime_type             varchar(60) NOT NULL,
  language              varchar(5),
  storage_path          text NOT NULL UNIQUE,
  extracted_text_path   text
);

CREATE TABLE lake.claim_document (
  claim_date            date NOT NULL,
  document_id           bigint REFERENCES lake.document,
  claim_number          varchar(20) NOT NULL,
  PRIMARY KEY (claim_number, document_id),
  FOREIGN KEY (claim_number, claim_date) REFERENCES ods.claim
);
CREATE TABLE lake.contract_document (
  contract_number       varchar(20) REFERENCES ods.contract,
  document_id           bigint REFERENCES lake.document,
  PRIMARY KEY (contract_number, document_id)
);
CREATE TABLE lake.party_document (
  party_id              bigint REFERENCES ods.party,
  document_id           bigint REFERENCES lake.document,
  PRIMARY KEY (party_id, document_id)
);
CREATE TABLE lake.document_tag (
  document_id           bigint REFERENCES lake.document ON DELETE CASCADE,
  model_version_id      int,
  confidence            numeric(4,3) CHECK (confidence BETWEEN 0 AND 1),
  tag_type              varchar(20),
  tag_value             varchar(60),
  PRIMARY KEY (document_id, tag_type, tag_value)
) WITH (fillfactor = 100);

CREATE TABLE analytics.health_measure (
  measure_id            varchar(30) PRIMARY KEY,
  measure_name          varchar(160) NOT NULL,
  factor_category       varchar(15) NOT NULL CHECK (factor_category IN
                         ('OUTCOME','CHANGEABLE','UNCHANGEABLE','HARD_TO_CHANGE','SOCIAL_ENV')),
  condition_code        varchar(10) REFERENCES ref.chronic_condition,
  unit                  varchar(30) NOT NULL
) WITH (fillfactor = 100);

CREATE TABLE analytics.geo_indicator (
  version_id            bigint REFERENCES lake.dataset_version,
  period_year           smallint,
  value                 numeric(14,4) NOT NULL,
  ci_low                numeric(14,4),
  ci_high               numeric(14,4),
  geo_level             varchar(10) CHECK (geo_level IN ('STATE','COUNTY','ZIP')),
  geo_code              varchar(5),
  measure_id            varchar(30) REFERENCES analytics.health_measure,
  population_group      varchar(30) DEFAULT 'ALL',
  PRIMARY KEY (geo_level, geo_code, measure_id, period_year, population_group, version_id)
) PARTITION BY LIST (geo_level);
CREATE TABLE analytics.geo_indicator_county PARTITION OF analytics.geo_indicator FOR VALUES IN ('COUNTY') WITH (fillfactor = 100);
CREATE TABLE analytics.geo_indicator_state  PARTITION OF analytics.geo_indicator FOR VALUES IN ('STATE')  WITH (fillfactor = 100);
CREATE TABLE analytics.geo_indicator_zip    PARTITION OF analytics.geo_indicator FOR VALUES IN ('ZIP')    WITH (fillfactor = 100);

CREATE TABLE analytics.model_version (
  model_version_id      int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  model_name            varchar(80) NOT NULL,
  trained_on_version_id bigint REFERENCES lake.dataset_version,
  approved_by           varchar(80),
  approved_at           timestamptz,
  fairness_review_ref   text,

  version_label         varchar(20),
  algorithm             varchar(80),
  model_status          varchar(12) CHECK (model_status IN ('CANDIDATE','APPROVED','RETIRED')),
  metrics               jsonb,
  artifact_path         text
);

CREATE TABLE analytics.county_risk_score (
  county_fips        char(5)      NOT NULL REFERENCES ref.county,
  model_version_id   int          NOT NULL REFERENCES analytics.model_version,
  scored_at          date         NOT NULL,
  predicted_value    numeric(8,4),
  actual_value       numeric(8,4),
  high_risk_prob     numeric(5,4),
  residual_z         numeric(8,4),
  cluster_id         smallint,
  risk_tier          varchar(8),
  PRIMARY KEY (county_fips, model_version_id)
);

CREATE TABLE analytics.account_risk_profile (
  account_id            bigint REFERENCES ods.account,
  as_of_date            date,
  model_version_id      int REFERENCES analytics.model_version,
  condition_code        varchar(10) REFERENCES ref.chronic_condition,
  expected_prevalence   numeric(6,4),
  risk_index            numeric(6,3),
  risk_tier             varchar(8),
  PRIMARY KEY (account_id, as_of_date, model_version_id, condition_code)
);
CREATE TABLE analytics.claims_forecast (
  product_code          varchar(20) REFERENCES ods.product,
  territory_id          bigint REFERENCES ods.sales_territory,
  forecast_period       date,
  model_version_id      int REFERENCES analytics.model_version,
  expected_claims       int,
  expected_amount       numeric(14,2),
  PRIMARY KEY (product_code, territory_id, forecast_period, model_version_id)
);
CREATE TABLE analytics.rating_factor (
  product_code          varchar(20) REFERENCES ods.product,
  territory_id          bigint REFERENCES ods.sales_territory,
  effective_date        date,
  model_version_id      int NOT NULL REFERENCES analytics.model_version,
  factor                numeric(6,4) NOT NULL CHECK (factor > 0),
  driver_measures       text,
  approved              boolean NOT NULL DEFAULT false,
  PRIMARY KEY (product_code, territory_id, effective_date)
);

CREATE VIEW ods.v_contract AS
SELECT c.*, p.lob_code AS contract_type
FROM ods.contract c JOIN ods.product p ON p.product_code = c.plan_product_code;

CREATE VIEW analytics.v_account_county_indicators AS
SELECT a.account_id, a.account_name, ad.county_fips, co.county_name, s.state_code,
       m.measure_id, m.measure_name, m.factor_category, m.condition_code,
       gi.period_year, gi.value, gi.version_id
FROM ods.account a
JOIN ref.address ad          ON ad.address_id = a.location_address_id
JOIN ref.county co           ON co.county_fips = ad.county_fips
JOIN ref.state s             ON s.state_fips = co.state_fips
JOIN analytics.geo_indicator gi ON gi.geo_level = 'COUNTY' AND gi.geo_code = ad.county_fips
JOIN analytics.health_measure m ON m.measure_id = gi.measure_id;

CREATE VIEW analytics.v_chronic_claims_by_county AS
SELECT ad.county_fips, cc.condition_code, date_trunc('year', cl.claim_date)::date AS claim_year,
       count(DISTINCT cl.claim_number) AS claims, sum(cl.amount_paid) AS paid
FROM ods.claim cl
JOIN ods.claim_diagnosis d   ON d.claim_number = cl.claim_number AND d.claim_date = cl.claim_date AND d.is_primary
JOIN ref.icd10_category ic   ON ic.icd10_category = d.icd10_category
JOIN ref.chronic_condition cc ON cc.condition_code = ic.condition_code
JOIN ods.contract ct         ON ct.contract_number = cl.contract_number
JOIN ods.account a           ON a.account_id = ct.account_id
JOIN ref.address ad          ON ad.address_id = a.location_address_id
GROUP BY 1, 2, 3;

CREATE VIEW lake.v_claim_documents AS
SELECT cd.claim_number, d.document_id, d.document_type, d.storage_path, d.classification,
       string_agg(t.tag_type || ':' || t.tag_value, ', ') AS tags
FROM lake.claim_document cd
JOIN lake.document d ON d.document_id = cd.document_id
LEFT JOIN lake.document_tag t ON t.document_id = d.document_id
GROUP BY 1, 2, 3, 4, 5;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eda_analyst') THEN CREATE ROLE eda_analyst NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eda_steward') THEN CREATE ROLE eda_steward NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eda_app')     THEN CREATE ROLE eda_app NOLOGIN; END IF;
END $$;
GRANT USAGE ON SCHEMA ref, analytics TO eda_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA ref, analytics TO eda_analyst;
GRANT USAGE ON SCHEMA ref, lake TO eda_steward;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA lake TO eda_steward;
GRANT USAGE ON SCHEMA ref, ods, lake TO eda_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ods TO eda_app;
