SELECT account_name, county_name, state_code, measure_id, factor_category, value
FROM analytics.v_account_county_indicators ORDER BY measure_id;
SELECT * FROM analytics.v_chronic_claims_by_county;
SELECT * FROM lake.v_claim_documents;
SELECT contract_number, contract_type FROM ods.v_contract;

\set ON_ERROR_STOP off
INSERT INTO ods.party_role (party_id, contract_number, benefit_seq, role, start_date) VALUES (1,'C0001',NULL,'OWNER','2024-01-01');
INSERT INTO ods.product VALUES ('BAD','Rider w/o plan','AH','RIDER',NULL);
INSERT INTO ods.party (party_id, party_type, name, date_of_birth) VALUES (2,'ORG','Org with DOB','2000-01-01');
INSERT INTO ods.claim_diagnosis VALUES ('CL001',2,'J44.9','E11',false);
