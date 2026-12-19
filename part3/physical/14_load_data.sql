\timing on
SELECT setseed(0.2433);
SET maintenance_work_mem = '256MB';

INSERT INTO ref.company VALUES ('GMC','GroupMaster Columbus'),('GMN','GroupMaster New York'),('FLX','Flex');
INSERT INTO ref.line_of_business VALUES ('LIFE','Life'),('AH','Accident & Health'),('FLEX','Flexible Spending Account');
INSERT INTO ref.role_code VALUES
 ('PARTY_ROLE','OWNER','Contract owner'),('PARTY_ROLE','PAYER','Premium payer'),('PARTY_ROLE','INSURED','Primary insured'),
 ('PARTY_ROLE','SPOUSE','Covered spouse'),('PARTY_ROLE','CHILD','Covered child'),('PARTY_ROLE','BENEFICIARY','Beneficiary'),
 ('ADMIN_ROLE','PRIMARY','Primary administrator'),('ADMIN_ROLE','BILLING','Billing contact'),
 ('ASSIGN_ROLE','ORIG_SERV','Original servicing'),('ASSIGN_ROLE','SERVICING','Servicing'),('ASSIGN_ROLE','ASSISTING','Assisting'),('ASSIGN_ROLE','BROKER','Broker'),
 ('AGENT_ROLE','WRITING','Writing agent'),('AGENT_ROLE','SERVICING','Servicing agent'),
 ('RELATION','SPOUSE','Spouse'),('RELATION','CHILD','Child'),('RELATION','GRANTOR','Grantor of trust');
INSERT INTO ref.status_code VALUES
 ('ACCOUNT','ACTIVE','Active'),('ACCOUNT','INACTIVE','Inactive'),
 ('CONTRACT','INFORCE','In force'),('CONTRACT','LAPSED','Lapsed'),('CONTRACT','TERMINATED','Terminated'),
 ('CLAIM','OPEN','Open'),('CLAIM','PENDED','Pended'),('CLAIM','PAID','Paid'),('CLAIM','DENIED','Denied'),('CLAIM','CLOSED','Closed'),
 ('ALIAS_REVIEW','PENDING','Pending'),('ALIAS_REVIEW','APPROVED','Approved'),
 ('QUOTE','RATED','Rated'),('QUOTE','OFFERED','Offered'),('QUOTE','ACCEPTED','Accepted'),('QUOTE','EXPIRED','Expired'),('QUOTE','DECLINED','Declined'),
 ('APPLICATION','AUTO_APPROVE','Straight-through approval'),('APPLICATION','APPROVE','Approved by underwriter'),
 ('APPLICATION','REFER','Referred to underwriter'),('APPLICATION','DECLINE','Declined');
INSERT INTO ref.chronic_condition VALUES ('CVD','Cardiovascular disease'),('DIAB','Diabetes'),('TUMOR','Tumor / cancer'),
 ('HLIP','Hyperlipemia'),('OBES','Obesity'),('CRD','Chronic respiratory disease');
INSERT INTO ref.icd10_category VALUES
 ('E10','Type 1 diabetes mellitus','DIAB'),('E11','Type 2 diabetes mellitus','DIAB'),
 ('I10','Essential (primary) hypertension','CVD'),('I25','Chronic ischemic heart disease','CVD'),('I63','Cerebral infarction','CVD'),
 ('E78','Disorders of lipoprotein metabolism','HLIP'),('E66','Overweight and obesity','OBES'),
 ('J44','Other chronic obstructive pulmonary disease','CRD'),('J45','Asthma','CRD'),
 ('C34','Malignant neoplasm of bronchus and lung','TUMOR'),('C50','Malignant neoplasm of breast','TUMOR'),
 ('S52','Fracture of forearm',NULL),('S82','Fracture of lower leg',NULL),('J06','Acute upper respiratory infection',NULL),
 ('M54','Dorsalgia',NULL),('K35','Acute appendicitis',NULL),('R07','Pain in throat and chest',NULL);

CREATE TEMP TABLE spine (county_fips char(5), state_code char(2), state_name text, county_name text, area_sqmi numeric);
\copy spine FROM '../datalake/lake/curated/county_spine.csv' WITH (FORMAT csv, HEADER true)
INSERT INTO ref.state SELECT DISTINCT left(county_fips,2), state_code, state_name FROM spine;
INSERT INTO ref.county (county_fips, state_fips, land_area_sqmi, county_name)
SELECT county_fips, left(county_fips,2), round(area_sqmi,2), county_name FROM spine;

INSERT INTO ref.zip_code (zip5, state_fips, primary_city)
SELECT to_char(10000 + 3*(rn-1) + k, 'FM00000'), left(county_fips,2), county_name
FROM (SELECT county_fips, county_name, row_number() OVER (ORDER BY county_fips) rn FROM spine) s, generate_series(0,2) k;
INSERT INTO ref.zip_county
SELECT to_char(10000 + 3*(rn-1) + k, 'FM00000'), county_fips, 1
FROM (SELECT county_fips, row_number() OVER (ORDER BY county_fips) rn FROM spine) s, generate_series(0,2) k;

CREATE TEMP TABLE s_src (LIKE lake.data_source);
\copy s_src FROM '../datalake/catalog/data_source.csv' WITH (FORMAT csv, HEADER true)
INSERT INTO lake.data_source OVERRIDING SYSTEM VALUE SELECT * FROM s_src;
CREATE TEMP TABLE s_asset (LIKE lake.data_asset);
\copy s_asset FROM '../datalake/catalog/data_asset.csv' WITH (FORMAT csv, HEADER true)
INSERT INTO lake.data_asset OVERRIDING SYSTEM VALUE SELECT * FROM s_asset;
CREATE TEMP TABLE s_ver (LIKE lake.dataset_version);
\copy s_ver FROM '../datalake/catalog/dataset_version.csv' WITH (FORMAT csv, HEADER true)
INSERT INTO lake.dataset_version OVERRIDING SYSTEM VALUE SELECT * FROM s_ver;
\copy lake.lineage   FROM '../datalake/catalog/lineage.csv'   WITH (FORMAT csv, HEADER true)
\copy lake.dq_result FROM '../datalake/catalog/dq_result.csv' WITH (FORMAT csv, HEADER true)
SELECT setval(pg_get_serial_sequence('lake.data_source','source_id'), (SELECT max(source_id) FROM lake.data_source));
SELECT setval(pg_get_serial_sequence('lake.data_asset','asset_id'), (SELECT max(asset_id) FROM lake.data_asset));
SELECT setval(pg_get_serial_sequence('lake.dataset_version','version_id'), (SELECT max(version_id) FROM lake.dataset_version));

\copy analytics.health_measure FROM '../datalake/lake/curated/health_measure.csv' WITH (FORMAT csv, HEADER true)
CREATE TEMP TABLE gi_stage (version_id bigint, measure_id text, geo_level text, geo_code text, period_year smallint,
                            population_group text, value numeric, ci_low numeric, ci_high numeric);
\copy gi_stage FROM '../datalake/lake/curated/geo_indicator.csv' WITH (FORMAT csv, HEADER true)

INSERT INTO analytics.geo_indicator (version_id, period_year, value, ci_low, ci_high, geo_level, geo_code, measure_id, population_group)
SELECT version_id, period_year, value, ci_low, ci_high, geo_level, geo_code, measure_id, population_group
FROM gi_stage ORDER BY geo_level, geo_code, measure_id, period_year;

CREATE TEMP TABLE cw AS
SELECT gi.geo_code AS county_fips, gi.value AS pop, coalesce(d.value, 11.5) AS diab_prev
FROM analytics.geo_indicator gi
LEFT JOIN analytics.geo_indicator d ON d.geo_level = 'COUNTY' AND d.geo_code = gi.geo_code AND d.measure_id = 'DIABETES'
WHERE gi.geo_level = 'COUNTY' AND gi.measure_id = 'POP_TOTAL';

INSERT INTO ref.address (zip5, county_fips, line1, city)
SELECT to_char(10000 + 3*(s.rn-1) + (g % 3), 'FM00000'), cw.county_fips,
       (1 + floor(random()*9999))::int || ' ' || (ARRAY['Main','Oak','Maple','Cedar','Elm','Pine','Lake','Hill','Park','Washington'])[1+floor(random()*10)::int] || ' St',
       s.county_name
FROM cw
JOIN (SELECT county_fips, county_name, row_number() OVER (ORDER BY county_fips) rn FROM spine) s USING (county_fips)
CROSS JOIN LATERAL generate_series(1, greatest(1, round(cw.pop / (SELECT sum(pop) FROM cw) * 400000)::int)) g
ORDER BY random();

INSERT INTO ods.party (party_id, date_of_birth, party_type, name, tax_id_token)
SELECT g,
       CASE WHEN g <= 300000 THEN DATE '1940-01-01' + floor(random()*25000)::int END,
       CASE WHEN g <= 300000 THEN 'PERSON' WHEN g <= 304500 THEN 'ORG' ELSE 'TRUST' END,
       CASE WHEN g <= 300000
            THEN (ARRAY['James','Mary','Robert','Patricia','John','Jennifer','Michael','Linda','David','Elizabeth','Keith','Shannon','Luis','Adi','Dana','Walt'])[1+floor(random()*16)::int]
                 || ' ' || (ARRAY['Smith','Johnson','Williams','Brown','Jones','Garcia','Miller','Davis','Rodriguez','Martinez','Hernandez','Lopez','Wilson','Anderson','Thomas','Taylor','Moore','Jackson','Martin','Lee'])[1+floor(random()*20)::int]
                 || ' ' || g
            WHEN g <= 304500 THEN 'Employer ' || g || ' Inc.'
            ELSE 'Family Trust ' || g END,
       'tok_' || md5(g::text || 'vault')
FROM generate_series(1, 305000) g;

INSERT INTO ods.party_address (party_id, address_id, start_date, address_type)
SELECT party_id, party_id, DATE '2015-01-01' + floor(random()*3000)::int, 'HOME' FROM ods.party;

INSERT INTO ods.account (account_id, location_address_id, employee_count, company_code, account_name, activity_status, naics_code)
SELECT g, 300000 + g, 5 + floor(random()*5000)::int, (ARRAY['GMC','GMN','FLX'])[1+floor(random()*3)::int],
       'Employer ' || (300000 + g) || ' Inc.', 'ACTIVE',
       (ARRAY['445110','722511','623110','238220','611110','621111','811111','812320'])[1+floor(random()*8)::int]
FROM generate_series(1, 5000) g;

INSERT INTO ods.account_member (account_id, party_id, start_date, department)
SELECT 1 + (p.party_id % 5000), p.party_id, DATE '2016-01-01' + floor(random()*3000)::int, 'General'
FROM ods.party p WHERE p.party_type = 'PERSON' AND random() < 0.7;

INSERT INTO ods.sales_territory (territory_id, parent_territory_id, name, level) VALUES (1, NULL, 'United States', 'TERRITORY');
INSERT INTO ods.sales_territory (territory_id, parent_territory_id, name, level)
SELECT 100 + state_fips::int, 1, state_name, 'STATE' FROM ref.state;
INSERT INTO ods.sales_territory (territory_id, parent_territory_id, name, level)
SELECT 1000 + state_fips::int*10 + d, 100 + state_fips::int, state_code || ' district ' || d, 'DISTRICT'
FROM ref.state, generate_series(1,3) d;
INSERT INTO ods.territory_county
SELECT 1000 + left(county_fips,2)::int*10 + 1 + (row_number() OVER (PARTITION BY left(county_fips,2) ORDER BY county_fips) % 3), county_fips
FROM ref.county;

INSERT INTO ods.associate (associate_id, date_of_birth, tenure_date, name)
SELECT g, DATE '1960-01-01' + floor(random()*12000)::int, DATE '2005-01-01' + floor(random()*7000)::int, 'Associate ' || g
FROM generate_series(1, 2000) g;
INSERT INTO ods.writing_number (associate_id, issue_date, company_code, writing_number)
SELECT associate_id, tenure_date, 'GMC', 'W' || lpad(associate_id::text, 7, '0') FROM ods.associate;
INSERT INTO ods.sitcode (sitcode_id, home_territory_id, issue_date, is_primary_chain, company_code, writing_number, sit_code, level)
SELECT w.associate_id,
       (SELECT territory_id FROM ods.sales_territory WHERE level = 'DISTRICT' ORDER BY random() + w.associate_id*0 LIMIT 1),
       w.issue_date, true, w.company_code, w.writing_number, '0', (ARRAY['DSC','RSC','SSC','TD'])[1 + (w.associate_id % 4)::int]
FROM ods.writing_number w;
UPDATE ods.sitcode s SET upline_sitcode_id = 1 + (s.sitcode_id % 200) WHERE s.sitcode_id > 200;

INSERT INTO ods.product (product_code, name, lob_code, product_type, plan_product_code) VALUES
 ('LIFE01','Term life 20','LIFE','PLAN',NULL), ('LIFE02','Whole life','LIFE','PLAN',NULL),
 ('AH01','Accident indemnity','AH','PLAN',NULL), ('AH02','Critical illness (dread disease)','AH','PLAN',NULL),
 ('AH03','Hospital indemnity','AH','PLAN',NULL), ('FLEX01','Health FSA','FLEX','PLAN',NULL),
 ('AH02R1','Diabetes care rider','AH','RIDER','AH02'), ('AH02R2','Cancer rider','AH','RIDER','AH02'),
 ('AH03R1','Spouse / child rider','AH','RIDER','AH03');
INSERT INTO ods.product_condition VALUES
 ('AH02','CVD'),('AH02','TUMOR'),('AH02','DIAB'),('AH02R1','DIAB'),('AH02R2','TUMOR'),('AH03','CRD'),('AH03','CVD');

CREATE TEMP TABLE c_stage AS
SELECT 'P' || lpad(g::text, 9, '0') AS contract_number,
       1 + floor(random()*300000)::bigint AS owner_id,
       CASE WHEN random() < 0.7 THEN 1 + floor(random()*5000)::bigint END AS account_id,
       DATE '2015-01-01' + floor(random()*4200)::int AS issue_date,
       (ARRAY['AH01','AH01','AH02','AH02','AH03','AH03','LIFE01','LIFE02','FLEX01'])[1+floor(random()*9)::int] AS plan
FROM generate_series(1, 250000) g;

INSERT INTO ods.contract (contract_number, account_id, issue_date, plan_product_code, status, billing_method)
SELECT contract_number, account_id, issue_date, plan,
       (ARRAY['INFORCE','INFORCE','INFORCE','INFORCE','LAPSED','TERMINATED'])[1+floor(random()*6)::int],
       CASE WHEN account_id IS NULL THEN (ARRAY['DIRECT','EFT'])[1+floor(random()*2)::int] ELSE 'PAYROLL' END
FROM c_stage;

INSERT INTO ods.contract_benefit (contract_number, benefit_seq, rider_product_code, effective_date, annual_premium, credit_territory_id)
SELECT c.contract_number, 1, NULL, c.issue_date, round((200 + random()*1800)::numeric, 2), tc.territory_id
FROM c_stage c
JOIN ref.address a ON a.address_id = c.owner_id
JOIN ods.territory_county tc ON tc.county_fips = a.county_fips;
INSERT INTO ods.contract_benefit (contract_number, benefit_seq, rider_product_code, effective_date, annual_premium, credit_territory_id)
SELECT c.contract_number, 2,
       CASE c.plan WHEN 'AH02' THEN (ARRAY['AH02R1','AH02R2'])[1+floor(random()*2)::int] ELSE 'AH03R1' END,
       c.issue_date + 365, round((60 + random()*400)::numeric, 2), cb.credit_territory_id
FROM c_stage c JOIN ods.contract_benefit cb ON cb.contract_number = c.contract_number AND cb.benefit_seq = 1
WHERE c.plan IN ('AH02','AH03') AND random() < 0.30;

INSERT INTO ods.party_role (party_id, contract_number, benefit_seq, role, start_date)
SELECT owner_id, contract_number, NULL, 'OWNER', issue_date FROM c_stage;
INSERT INTO ods.party_role (party_id, contract_number, benefit_seq, role, start_date)
SELECT owner_id, contract_number, 1, 'INSURED', issue_date FROM c_stage;
INSERT INTO ods.party_role (party_id, contract_number, benefit_seq, role, start_date, end_date)
SELECT 1 + ((c.owner_id + 7919) % 300000), cb.contract_number, 2, 'SPOUSE', cb.effective_date,
       CASE WHEN random() < 0.15 THEN cb.effective_date + 900 END
FROM ods.contract_benefit cb JOIN c_stage c USING (contract_number) WHERE cb.benefit_seq = 2;

INSERT INTO ods.benefit_agent (contract_number, benefit_seq, sitcode_id, agent_role, start_date, commission_rate)
SELECT contract_number, benefit_seq, 1 + floor(random()*2000)::bigint, 'WRITING', effective_date,
       round((0.05 + random()*0.25)::numeric, 4)
FROM ods.contract_benefit;

CREATE TEMP TABLE ah AS
SELECT cb.contract_number, cb.benefit_seq, c.owner_id AS party_id, cb.effective_date, cw.diab_prev
FROM ods.contract_benefit cb
JOIN c_stage c USING (contract_number)
JOIN ref.address a ON a.address_id = c.owner_id
JOIN cw ON cw.county_fips = a.county_fips
WHERE coalesce(cb.rider_product_code, c.plan) LIKE 'AH%';

CREATE TEMP TABLE cl_stage AS
SELECT 'CL' || nextval('ods.claim_number_seq') AS claim_number, ah.contract_number, ah.benefit_seq, ah.party_id, ah.diab_prev,
       greatest(ah.effective_date, DATE '2019-01-01')
         + floor(random() * (DATE '2026-11-30' - greatest(ah.effective_date, DATE '2019-01-01')))::int AS claim_date
FROM ah CROSS JOIN LATERAL generate_series(1, floor(random()*21 + ah.benefit_seq*0)::int) g
WHERE ah.effective_date < DATE '2026-11-30';

INSERT INTO ods.claim (claim_number, contract_number, benefit_seq, claimant_party_id, claim_date, incurred_date,
                       amount_claimed, amount_paid, status)
SELECT claim_number, contract_number, benefit_seq, party_id, claim_date, claim_date - floor(random()*30)::int,
       round((exp(5 + random()*3))::numeric, 2),
       CASE WHEN claim_date < DATE '2026-09-01' AND random() < 0.85 THEN round((exp(5 + random()*2.6))::numeric, 2) END,
       CASE WHEN claim_date >= DATE '2026-09-01' THEN (ARRAY['OPEN','PENDED'])[1+floor(random()*2)::int]
            ELSE (ARRAY['PAID','PAID','PAID','CLOSED','DENIED'])[1+floor(random()*5)::int] END
FROM cl_stage
ORDER BY claim_date;

INSERT INTO ods.claim_diagnosis (claim_number, claim_date, diagnosis_seq, is_primary, icd10_category, icd10_code)
SELECT claim_number, claim_date, 1, true, cat, cat || '.' || floor(random()*9)::int
FROM (SELECT claim_number, claim_date,
             CASE WHEN random() < diab_prev / 100.0 * 1.6 THEN 'E11'
                  ELSE (ARRAY['I10','I25','I63','C50','C34','E78','E66','J44','J45','S52','S82','J06','M54','K35','R07','E10'])[1+floor(random()*16)::int]
             END AS cat
      FROM cl_stage) x
ORDER BY claim_date;
INSERT INTO ods.claim_diagnosis (claim_number, claim_date, diagnosis_seq, is_primary, icd10_category, icd10_code)
SELECT claim_number, claim_date, 2, false, 'E78', 'E78.5' FROM cl_stage WHERE random() < 0.2 ORDER BY claim_date;

INSERT INTO ods.quote (quote_id, requested_at, prospect_party_id, account_id, sitcode_id, territory_id, valid_until,
                       total_monthly_prem, county_fips, status, channel)
SELECT g, ts, pid, CASE WHEN ch = 'EMPLOYER' THEN 1 + floor(random()*5000)::bigint END,
       CASE WHEN ch = 'AGENT' THEN 1 + floor(random()*2000)::bigint END, tc.territory_id,
       (ts + interval '30 days')::date, round((20 + random()*180)::numeric, 2), a.county_fips,
       (ARRAY['RATED','OFFERED','OFFERED','ACCEPTED','EXPIRED','EXPIRED','DECLINED'])[1+floor(random()*7)::int], ch
FROM (SELECT g, TIMESTAMPTZ '2025-01-01' + random() * (TIMESTAMPTZ '2026-12-01' - TIMESTAMPTZ '2025-01-01') AS ts,
             1 + floor(random()*300000)::bigint AS pid,
             (ARRAY['WEB','WEB','AGENT','EMPLOYER'])[1+floor(random()*4)::int] AS ch
      FROM generate_series(1, 600000) g) q
JOIN ref.address a ON a.address_id = q.pid
JOIN ods.territory_county tc ON tc.county_fips = a.county_fips
ORDER BY ts;

INSERT INTO ods.quote_line (quote_id, requested_at, coverage_amount, base_rate, rating_factor, monthly_premium, line_no, insured_role, product_code)
SELECT q.quote_id, q.requested_at, 10000 * (1 + floor(random()*10)), round((15 + random()*60)::numeric,2), 1,
       round((15 + random()*60)::numeric,2), l, CASE l WHEN 1 THEN 'INSURED' WHEN 2 THEN 'SPOUSE' ELSE 'CHILD' END,
       (ARRAY['AH01','AH02','AH03','LIFE01'])[1+floor(random()*4)::int]
FROM ods.quote q CROSS JOIN LATERAL generate_series(1, 1 + floor(random()*2.2 + q.quote_id*0)::int) l;

INSERT INTO ods.application (quote_id, quote_requested_at, submitted_at, decided_at, uw_decision)
SELECT quote_id, requested_at, requested_at + interval '2 days', requested_at + interval '3 days',
       (ARRAY['AUTO_APPROVE','AUTO_APPROVE','APPROVE','REFER','DECLINE'])[1+floor(random()*5)::int]
FROM ods.quote WHERE status = 'ACCEPTED';

INSERT INTO lake.document (asset_id, created_at, retain_until, document_type, sha256, classification, mime_type, language, storage_path)
SELECT 131, claim_date + interval '1 day', claim_date + 3650, 'CLAIM_NOTE',
       encode(sha256(claim_number::bytea), 'hex'), 'PHI', 'text/plain', 'en',
       'abfss://raw@bf2568edalake.dfs.core.windows.net/claim_notes/' || to_char(claim_date,'YYYY/MM/') || claim_number || '.txt'
FROM ods.claim WHERE substr(claim_number, 3)::bigint % 40 = 0 ORDER BY claim_number;
INSERT INTO lake.claim_document (claim_date, document_id, claim_number)
SELECT c.claim_date, d.document_id, c.claim_number
FROM lake.document d
JOIN ods.claim c ON c.claim_number = substring(d.storage_path FROM '/(CL\d+)\.txt$');

ANALYZE;
SELECT 'party' t, count(*) FROM ods.party UNION ALL SELECT 'contract', count(*) FROM ods.contract
UNION ALL SELECT 'contract_benefit', count(*) FROM ods.contract_benefit UNION ALL SELECT 'party_role', count(*) FROM ods.party_role
UNION ALL SELECT 'claim', count(*) FROM ods.claim UNION ALL SELECT 'claim_diagnosis', count(*) FROM ods.claim_diagnosis
UNION ALL SELECT 'quote', count(*) FROM ods.quote UNION ALL SELECT 'quote_line', count(*) FROM ods.quote_line
UNION ALL SELECT 'application', count(*) FROM ods.application UNION ALL SELECT 'geo_indicator', count(*) FROM analytics.geo_indicator
UNION ALL SELECT 'document', count(*) FROM lake.document UNION ALL SELECT 'claim_document', count(*) FROM lake.claim_document;
