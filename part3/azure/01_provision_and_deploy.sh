#!/usr/bin/env bash
set -euo pipefail
RG=rg-bf2568-eda; LOC=eastus
SA=bf2568edalake
PG=bf2568-eda-pg; PGADMIN=edaadmin
PGPASS=${PGPASS:?"export PGPASS=<strong password> first"}
MYIP=$(curl -s https://api.ipify.org)

az group create -n $RG -l $LOC -o none

az storage account create -n $SA -g $RG -l $LOC --sku Standard_LRS --kind StorageV2 \
   --hns true --allow-blob-public-access false --min-tls-version TLS1_2 -o none
for c in raw cleaned curated sandbox; do
  az storage fs create -n $c --account-name $SA --auth-mode login -o none
done
cat > /tmp/lifecycle.json <<'EOF'
{"rules":[
 {"name":"raw-to-cool","enabled":true,"type":"Lifecycle","definition":{"filters":{"blobTypes":["blockBlob"],"prefixMatch":["raw/"]},
  "actions":{"baseBlob":{"tierToCool":{"daysAfterModificationGreaterThan":90}}}}},
 {"name":"sandbox-expire","enabled":true,"type":"Lifecycle","definition":{"filters":{"blobTypes":["blockBlob"],"prefixMatch":["sandbox/"]},
  "actions":{"baseBlob":{"delete":{"daysAfterModificationGreaterThan":30}}}}}]}
EOF
az storage account management-policy create --account-name $SA -g $RG --policy @/tmp/lifecycle.json -o none

for c in raw cleaned curated; do
  az storage fs directory upload -f $c --account-name $SA --auth-mode login \
     -s "../datalake/lake/$c/*" --recursive -o none
done

az postgres flexible-server create -g $RG -n $PG -l $LOC --version 16 \
   --tier Burstable --sku-name Standard_B1ms --storage-size 64 \
   --admin-user $PGADMIN --admin-password "$PGPASS" --public-access $MYIP -y -o none
az postgres flexible-server parameter set -g $RG -s $PG --name azure.extensions \
   --value "PG_TRGM,BTREE_GIN,PG_CRON,PAGEINSPECT,PG_STAT_STATEMENTS" -o none
az postgres flexible-server parameter set -g $RG -s $PG --name shared_preload_libraries \
   --value "pg_cron,pg_stat_statements" -o none
az postgres flexible-server parameter set -g $RG -s $PG --name cron.database_name --value eda -o none
az postgres flexible-server parameter set -g $RG -s $PG --name random_page_cost --value 1.1 -o none
az postgres flexible-server parameter set -g $RG -s $PG --name enable_partitionwise_join --value on -o none
az postgres flexible-server parameter set -g $RG -s $PG --name enable_partitionwise_aggregate --value on -o none
az postgres flexible-server restart -g $RG -n $PG -o none
az postgres flexible-server db create -g $RG -s $PG -d eda -o none

export PGHOST=$PG.postgres.database.azure.com PGUSER=$PGADMIN PGPASSWORD=$PGPASS PGDATABASE=eda PGSSLMODE=require
cd ../physical
psql -v ON_ERROR_STOP=1 -f 10_physical_schema.sql
psql -v ON_ERROR_STOP=1 -f 14_load_data.sql
psql -v ON_ERROR_STOP=1 -f 05_baseline_part2.sql
psql -v ON_ERROR_STOP=1 -f 11_indexes.sql
psql -v ON_ERROR_STOP=1 -f 12_materialized_views.sql
psql -v ON_ERROR_STOP=1 -c "ALTER DATABASE eda SET enable_partitionwise_join = on" \
                        -f 13_cluster_and_stats.sql
psql -c "CREATE EXTENSION IF NOT EXISTS pg_cron; SELECT cron.schedule('mv-nightly','15 2 * * *','CALL analytics.refresh_nightly()');"
python 15_benchmark.py
cd ../ml && python train_models.py && cd ../physical && psql -f 16_hybrid_insights.sql

az eventhubs namespace create -g $RG -n bf2568-eda-eh -l $LOC --sku Standard -o none
az eventhubs eventhub create -g $RG --namespace-name bf2568-eda-eh -n quote-events --partition-count 2 -o none
az eventhubs eventhub update -g $RG --namespace-name bf2568-eda-eh -n quote-events \
   --enable-capture true --capture-interval 300 --destination-name EventHubArchive.AzureBlockBlob \
   --storage-account $SA --blob-container raw \
   --archive-name-format "{Namespace}/{EventHub}/{PartitionId}/{Year}/{Month}/{Day}/{Hour}/{Minute}/{Second}" -o none
az stream-analytics job create -g $RG -n bf2568-quote-asa -l $LOC --compatibility-level 1.2 -o none

az synapse workspace create -g $RG -n bf2568-eda-syn -l $LOC --storage-account $SA --file-system curated \
   --sql-admin-login-user sqladmin --sql-admin-login-password "$PGPASS" -o none
az synapse workspace firewall-rule create -g $RG --workspace-name bf2568-eda-syn -n me \
   --start-ip-address $MYIP --end-ip-address $MYIP -o none

az extension add -n ml -y
az ml workspace create -g $RG -n bf2568-eda-ml -l $LOC -o none
az ml compute create -g $RG -w bf2568-eda-ml -n cpu-small --type AmlCompute --size Standard_DS3_v2 \
   --min-instances 0 --max-instances 1 -o none
az ml job create -g $RG -w bf2568-eda-ml -f 04_azureml_train_job.yml
echo "Done. Screenshots for the report: resource group overview, PG query results, ML job metrics."
