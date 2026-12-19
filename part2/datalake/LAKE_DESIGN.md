# Data lake design (Azure Data Lake Storage Gen2: account `bf2568edalake`)

## Zones (one container each)
| Zone | Contents | Rules |
|---|---|---|
| raw | Files exactly as downloaded | Immutable; path `raw/<source>/ingest_date=YYYY-MM-DD/<file>`; SHA-256 + row count recorded in `lake.dataset_version` |
| cleaned | Typed columns, 5-digit county FIPS, standard nulls, text extracted from PDFs/images | One Parquet file per source and ingest date |
| curated | Long indicator table (measure, geo_level, geo_code, year, value, CI) = shape of `analytics.geo_indicator`; document NLP tags | Only zone loaded into PostgreSQL |
| sandbox | Analyst scratch space | Never loaded into the EDA |

## Folder layout
```
raw/      cdc_places/ cdc_cdi/ cdc_brfss/ chr_county_rankings/ census_acs/ census_gazetteer/
          epa_aqs/ usda_food_atlas/ hud_zip_county/ cdc_mmwr_reports/ internal_claim_documents/
cleaned/  health/ demographic/ environment/ geography/ documents_text/
curated/  health/ geo_reference/ indicator_long/ document_tags/
sandbox/
```

## Flow
source -> raw (download + checksum) -> cleaned (type, standardise FIPS, OCR/text) -> curated (long format)
-> PostgreSQL `analytics.geo_indicator`, with every step recorded in `lake.dataset_version` and `lake.lineage`.

Datasets, URLs, geographic grain and join keys: see `data_catalog.csv`.
