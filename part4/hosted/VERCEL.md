# Hosted demo on Vercel + Neon

The hosted demo runs the workflow application (`api/index.py` -> `part4/eda_app`) as a Vercel
Python function on a reduced copy of the database (20,350 parties, 15,000 contracts, 20,000 quotes,
all 245,614 real health-indicator rows), built with `14_load_data_demo.sql` and exported as `eda_demo.dump`.
The data pipeline and model training need scikit-learn and a persistent file system, so they run on
the data platform (locally or on Azure); the hosted site shows their results and lets an actuary approve
a held candidate (`datadriven/governance.py`).

1. Vercel -> Add New -> Project -> import the GitHub repository; Root Directory = repository root; Deploy.
2. Project -> Storage -> Create Database -> Neon (Postgres), free plan -> connect it to the project
   (this sets DATABASE_URL / POSTGRES_URL).
3. Load the data (from a Mac with the PostgreSQL client, `brew install libpq`):
   `pg_restore --no-owner --no-acl -d "<DATABASE_URL_UNPOOLED>" eda_demo.dump`
4. Project -> Deployments -> Redeploy.
