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
 ('CLAIM','OPEN','Open'),('CLAIM','PAID','Paid'),('CLAIM','DENIED','Denied'),
 ('ALIAS_REVIEW','PENDING','Pending'),('ALIAS_REVIEW','APPROVED','Approved');
INSERT INTO ref.chronic_condition VALUES ('CVD','Cardiovascular disease'),('DIAB','Diabetes'),('TUMOR','Tumor / cancer'),
 ('HLIP','Hyperlipemia'),('OBES','Obesity'),('CRD','Chronic respiratory disease');
INSERT INTO ref.icd10_category VALUES
 ('E10','Type 1 diabetes mellitus','DIAB'),('E11','Type 2 diabetes mellitus','DIAB'),
 ('I10','Essential (primary) hypertension','CVD'),('I25','Chronic ischemic heart disease','CVD'),
 ('E78','Disorders of lipoprotein metabolism','HLIP'),('E66','Overweight and obesity','OBES'),
 ('J44','Other chronic obstructive pulmonary disease','CRD'),('J45','Asthma','CRD'),
 ('C34','Malignant neoplasm of bronchus and lung','TUMOR'),('S52','Fracture of forearm',NULL);
INSERT INTO ref.state VALUES ('36','NY','New York'),('39','OH','Ohio');
INSERT INTO ref.county VALUES ('36061','36','New York County'),('39049','39','Franklin County');
INSERT INTO ref.zip_code VALUES ('10012','New York','36'),('43215','Columbus','39');
INSERT INTO ref.zip_county VALUES ('10012','36061',1),('43215','39049',1);
INSERT INTO analytics.health_measure VALUES
 ('DIABETES','Diagnosed diabetes among adults','OUTCOME','DIAB','crude %'),
 ('CHD','Coronary heart disease among adults','OUTCOME','CVD','crude %'),
 ('OBESITY','Obesity among adults','OUTCOME','OBES','crude %'),
 ('COPD','COPD among adults','OUTCOME','CRD','crude %'),
 ('HIGHCHOL','High cholesterol among adults screened','OUTCOME','HLIP','crude %'),
 ('CSMOKING','Current cigarette smoking among adults','CHANGEABLE',NULL,'crude %'),
 ('LPA','No leisure-time physical activity among adults','CHANGEABLE',NULL,'crude %'),
 ('SLEEP','Short sleep duration among adults','CHANGEABLE',NULL,'crude %'),
 ('BINGE','Binge drinking among adults','CHANGEABLE',NULL,'crude %'),
 ('MEDIAN_AGE','Median age (ACS)','UNCHANGEABLE',NULL,'years'),
 ('MED_HH_INC','Median household income (ACS)','HARD_TO_CHANGE',NULL,'USD'),
 ('PM25','Annual mean PM2.5 (EPA AQS)','SOCIAL_ENV',NULL,'ug/m3');

INSERT INTO lake.data_source (publisher, source_name, landing_url, license, access_method) VALUES
 ('CDC','PLACES: Local Data for Better Health (County)','https://www.cdc.gov/places/','Public domain','API');
INSERT INTO lake.data_asset (source_id, asset_name, zone, data_form, file_format, storage_path, geo_grain, refresh_frequency)
 VALUES (1,'places_county','CURATED','STRUCTURED','parquet','abfss://curated@bf2568edalake.dfs.core.windows.net/health/places_county/','COUNTY','ANNUAL');
INSERT INTO lake.dataset_version (asset_id, period_start, period_end, row_count, storage_path)
 VALUES (1,'2023-01-01','2023-12-31',4,'abfss://curated@bf2568edalake.dfs.core.windows.net/health/places_county/release=TEST/');
INSERT INTO analytics.geo_indicator (version_id, measure_id, geo_level, geo_code, period_year, value) VALUES
 (1,'DIABETES','COUNTY','36061',2023,10.0),(1,'CSMOKING','COUNTY','36061',2023,10.0),
 (1,'DIABETES','COUNTY','39049',2023,10.0),(1,'CSMOKING','COUNTY','39049',2023,10.0);

INSERT INTO ref.address (line1, city, zip5, county_fips) VALUES ('1 Test Plaza','New York','10012','36061');
INSERT INTO ods.account (account_id, company_code, account_name, location_address_id, employee_count, activity_status)
 VALUES (1,'GMN','Test Employer Inc',1,250,'ACTIVE');
INSERT INTO ods.party (party_id, party_type, name, date_of_birth) VALUES (1,'PERSON','Test Person','1980-01-01');
INSERT INTO ods.associate (associate_id, name) VALUES (1,'Test Agent');
INSERT INTO ods.sales_territory VALUES (1,'Northeast','REGION',NULL);
INSERT INTO ods.writing_number VALUES ('GMN','W100',1,'2020-01-01');
INSERT INTO ods.sitcode (sitcode_id, company_code, writing_number, sit_code, is_primary_chain, issue_date, home_territory_id)
 VALUES (1,'GMN','W100','0',true,'2020-01-01',1);
INSERT INTO ods.product VALUES ('AH-PLAN1','Accident Plan 1','AH','PLAN',NULL);
INSERT INTO ods.product_condition VALUES ('AH-PLAN1','DIAB');
INSERT INTO ods.contract VALUES ('C0001','AH-PLAN1',1,'2024-01-01','CONTRACT','INFORCE','PAYROLL');
INSERT INTO ods.contract_benefit VALUES ('C0001',1,NULL,'2024-01-01',NULL,480.00,1);
INSERT INTO ods.party_role (party_id, contract_number, benefit_seq, role, start_date) VALUES (1,'C0001',NULL,'OWNER','2024-01-01');
INSERT INTO ods.claim VALUES ('CL001','C0001',1,1,'2025-03-01','2025-02-20',1200,900,'CLAIM','PAID');
INSERT INTO ods.claim_diagnosis VALUES ('CL001',1,'E11.9','E11',true);
INSERT INTO lake.document (document_type, storage_path, mime_type, sha256, classification)
 VALUES ('CLAIM_NOTE','abfss://raw@bf2568edalake.dfs.core.windows.net/documents/claim_notes/CL001_note1.txt','text/plain',repeat('0',64),'PHI');
INSERT INTO lake.claim_document VALUES ('CL001',1);
INSERT INTO lake.document_tag VALUES (1,'CONDITION','DIAB',0.930);
