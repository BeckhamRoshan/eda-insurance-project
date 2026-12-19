CREATE DATABASE eda_lake;
GO
USE eda_lake;
GO
CREATE EXTERNAL DATA SOURCE curated WITH (LOCATION = 'https://bf2568edalake.dfs.core.windows.net/curated');
GO

SELECT LEFT(gi.geo_code, 2)                                   AS state_fips,
       AVG(CASE WHEN gi.measure_id = 'DIABETES' THEN gi.value END) AS avg_diabetes,
       AVG(CASE WHEN gi.measure_id = 'CSMOKING' THEN gi.value END) AS avg_smoking,
       COUNT(DISTINCT gi.geo_code)                            AS counties
FROM OPENROWSET(BULK 'geo_indicator.parquet', DATA_SOURCE = 'curated', FORMAT = 'PARQUET') AS gi
JOIN OPENROWSET(BULK 'health_measure.parquet', DATA_SOURCE = 'curated', FORMAT = 'PARQUET') AS hm
     ON hm.measure_id = gi.measure_id
WHERE gi.geo_level = 'COUNTY'
GROUP BY LEFT(gi.geo_code, 2)
ORDER BY avg_diabetes DESC;

GO
CREATE VIEW dbo.v_county_indicator AS
SELECT gi.geo_code AS county_fips, gi.measure_id, hm.factor_category, hm.condition_code, gi.value, gi.period_year
FROM OPENROWSET(BULK 'geo_indicator.parquet', DATA_SOURCE = 'curated', FORMAT = 'PARQUET') AS gi
JOIN OPENROWSET(BULK 'health_measure.parquet', DATA_SOURCE = 'curated', FORMAT = 'PARQUET') AS hm
     ON hm.measure_id = gi.measure_id
WHERE gi.geo_level = 'COUNTY';
GO
