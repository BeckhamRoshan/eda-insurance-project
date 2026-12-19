#!/usr/bin/env bash
# Rebuild the whole EDA database (Parts III + IV) and bootstrap the champion models.
# Requires PostgreSQL 16 client/server and the Python packages in requirements.txt.
#   PGHOST=/tmp PGUSER=postgres ./setup_db.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export PGHOST="${PGHOST:-/tmp}" PGUSER="${PGUSER:-postgres}" PGDATABASE="${PGDATABASE:-eda}"
psql -d postgres -q -c "DROP DATABASE IF EXISTS ${PGDATABASE}" -c "CREATE DATABASE ${PGDATABASE}"
psql -q -c "ALTER DATABASE ${PGDATABASE} SET timezone = 'America/New_York'"
cd "$HERE/../part3/physical"            # Part III scripts use paths relative to this folder
for f in 10_physical_schema.sql 14_load_data.sql 11_indexes.sql 12_materialized_views.sql 13_cluster_and_stats.sql; do
  echo "== part3/physical/$f"; psql -q -v ON_ERROR_STOP=1 -f "$f" > /dev/null
done
cd "$HERE"
echo "== part4/sql/20_part4_workflow.sql"; psql -q -v ON_ERROR_STOP=1 -f sql/20_part4_workflow.sql > /dev/null
rm -rf lake/raw lake/curated models/*.joblib
python3 -m datadriven.pipeline bootstrap
echo "database ready - start the app with: python3 -m eda_app.web"
