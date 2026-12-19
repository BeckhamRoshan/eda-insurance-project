\pset footer off
\echo '--- I1  In-force A&H exposure by model risk tier of the owner''s county'
SELECT s.risk_tier, count(DISTINCT c.contract_number) AS contracts,
       round(sum(cb.annual_premium)/1e6, 2) AS annual_premium_musd,
       round(avg(s.predicted_value), 2)     AS avg_pred_diabetes_pct,
       round(avg(rf.factor), 4)             AS avg_proposed_territory_factor
FROM ods.contract c
JOIN ods.contract_benefit cb ON cb.contract_number = c.contract_number AND cb.termination_date IS NULL
JOIN ods.product p           ON p.product_code = coalesce(cb.rider_product_code, c.plan_product_code) AND p.lob_code = 'AH'
JOIN ods.party_role pr       ON pr.contract_number = c.contract_number AND pr.role = 'OWNER'
JOIN ods.party_address pa    ON pa.party_id = pr.party_id AND pa.end_date IS NULL
JOIN ref.address a           ON a.address_id = pa.address_id
JOIN analytics.county_risk_score s ON s.county_fips = a.county_fips AND s.model_version_id = 1
JOIN ods.territory_county tc ON tc.county_fips = a.county_fips
JOIN analytics.rating_factor rf ON rf.territory_id = tc.territory_id AND rf.product_code = c.plan_product_code
WHERE c.status = 'INFORCE'
GROUP BY s.risk_tier ORDER BY avg_pred_diabetes_pct;

\echo '--- I2  Sales districts with the largest share of A&H premium from HIGH-tier counties (pricing / product review)'
SELECT st.name AS territory, round(sum(cb.annual_premium)/1e3) AS ah_premium_k,
       round(100.0 * coalesce(sum(cb.annual_premium) FILTER (WHERE s.risk_tier = 'HIGH'), 0) / sum(cb.annual_premium), 1) AS pct_from_high_tier
FROM ods.contract_benefit cb
JOIN ods.contract c         ON c.contract_number = cb.contract_number
JOIN ods.product p          ON p.product_code = coalesce(cb.rider_product_code, c.plan_product_code) AND p.lob_code = 'AH'
JOIN ods.sales_territory st ON st.territory_id = cb.credit_territory_id
JOIN ods.party_role pr      ON pr.contract_number = cb.contract_number AND pr.role = 'OWNER'
JOIN ods.party_address pa   ON pa.party_id = pr.party_id AND pa.end_date IS NULL
JOIN ref.address a          ON a.address_id = pa.address_id
JOIN analytics.county_risk_score s ON s.county_fips = a.county_fips AND s.model_version_id = 1
WHERE cb.termination_date IS NULL
GROUP BY st.name HAVING sum(cb.annual_premium) > 200000
ORDER BY pct_from_high_tier DESC LIMIT 8;

\echo '--- I3  Emerging-risk counties (M4 residual z >= 2.5) where the insurer has members'
SELECT c.county_name, st.state_code, s.actual_value AS diabetes_pct, s.predicted_value AS expected_pct,
       s.residual_z, count(DISTINCT pa.party_id) AS members
FROM analytics.county_risk_score s
JOIN ref.county c  ON c.county_fips = s.county_fips
JOIN ref.state st  ON st.state_fips = c.state_fips
JOIN ref.address a ON a.county_fips = s.county_fips
JOIN ods.party_address pa ON pa.address_id = a.address_id AND pa.end_date IS NULL
WHERE s.model_version_id = 1 AND s.residual_z >= 2.5
GROUP BY 1,2,3,4,5 ORDER BY members DESC LIMIT 8;

\echo '--- I4  NLP tags (unstructured) vs. coded diagnoses (structured): agreement per condition'
WITH coded AS (
  SELECT cd.document_id, ic.condition_code
  FROM lake.claim_document cd
  JOIN ods.claim_diagnosis dg ON dg.claim_number = cd.claim_number AND dg.claim_date = cd.claim_date
  JOIN ref.icd10_category ic ON ic.icd10_category = dg.icd10_category
  WHERE ic.condition_code IS NOT NULL)
SELECT t.tag_value AS condition, count(*) AS tagged_notes,
       round(100.0 * count(c.document_id) / count(*), 1) AS pct_confirmed_by_coding,
       round(avg(t.confidence), 3) AS avg_confidence
FROM lake.document_tag t
LEFT JOIN coded c ON c.document_id = t.document_id AND c.condition_code = t.tag_value
GROUP BY 1 ORDER BY 2 DESC;

\echo '--- I5  Employer groups by risk tier (group level only - no individual scores)'
SELECT risk_tier, count(*) AS accounts, round(avg(risk_index), 3) AS avg_p_high,
       round(avg(expected_prevalence) * 100, 2) AS avg_expected_diabetes_pct
FROM analytics.account_risk_profile GROUP BY 1 ORDER BY 3;

\echo '--- Part II verification views still work on the physical schema'
SELECT account_name, county_name, state_code, measure_id, factor_category, value
FROM analytics.v_account_county_indicators WHERE account_id = 1 AND measure_id IN ('DIABETES','CSMOKING') ORDER BY measure_id;
SELECT * FROM analytics.v_chronic_claims_by_county WHERE county_fips = '36061' AND claim_year = '2025-01-01' ORDER BY condition_code;
SELECT * FROM lake.v_claim_documents ORDER BY document_id LIMIT 2;
SELECT contract_number, contract_type FROM ods.v_contract ORDER BY contract_number LIMIT 2;
