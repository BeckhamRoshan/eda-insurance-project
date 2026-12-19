CREATE INDEX ix_party_token_hash   ON ods.party USING hash (tax_id_token);

CREATE INDEX ix_party_name_trgm    ON ods.party USING gin (name gin_trgm_ops);

CREATE INDEX ix_party_role_current ON ods.party_role (party_id)
       INCLUDE (contract_number, benefit_seq, role)
       WHERE end_date IS NULL;
CREATE INDEX ix_party_role_contract ON ods.party_role (contract_number, benefit_seq);

CREATE INDEX ix_contract_account   ON ods.contract (account_id) WHERE account_id IS NOT NULL;
CREATE INDEX ix_contract_plan      ON ods.contract (plan_product_code);
CREATE INDEX ix_benefit_agent_sit  ON ods.benefit_agent (sitcode_id);
CREATE INDEX ix_sitcode_upline     ON ods.sitcode (upline_sitcode_id);
CREATE INDEX ix_account_member_cur ON ods.account_member (account_id) WHERE end_date IS NULL;
CREATE INDEX ix_account_member_pty ON ods.account_member (party_id);
CREATE INDEX ix_cb_territory       ON ods.contract_benefit (credit_territory_id);

CREATE INDEX ix_claim_contract     ON ods.claim (contract_number, benefit_seq, claim_date DESC);
CREATE INDEX ix_claim_party        ON ods.claim (claimant_party_id);

CREATE INDEX ix_claim_date_brin    ON ods.claim USING brin (claim_date) WITH (pages_per_range = 32);

CREATE INDEX ix_claim_open         ON ods.claim (status, claim_date) WHERE status IN ('OPEN','PENDED');

CREATE INDEX ix_claim_number       ON ods.claim (claim_number);
CREATE INDEX ix_zip_county_county  ON ref.zip_county (county_fips);

CREATE INDEX ix_cdiag_category     ON ods.claim_diagnosis (icd10_category, claim_date) WHERE is_primary;

CREATE INDEX ix_address_county     ON ref.address (county_fips);
CREATE INDEX ix_party_address_cur  ON ods.party_address (address_id) WHERE end_date IS NULL;
CREATE INDEX ix_account_address    ON ods.account (location_address_id);

CREATE INDEX ix_gi_measure         ON analytics.geo_indicator (measure_id, period_year) INCLUDE (geo_code, value);

CREATE INDEX ix_quote_party        ON ods.quote (prospect_party_id);
CREATE INDEX ix_quote_ts_brin      ON ods.quote USING brin (requested_at);
CREATE INDEX ix_quote_open         ON ods.quote (county_fips) WHERE status IN ('RATED','OFFERED');
CREATE INDEX ix_application_open   ON ods.application (submitted_at) WHERE uw_decision = 'REFER';

CREATE INDEX ix_doc_tag_value      ON lake.document_tag (tag_type, tag_value) INCLUDE (confidence);
CREATE INDEX ix_claim_doc_claim    ON lake.claim_document (claim_number, claim_date);
