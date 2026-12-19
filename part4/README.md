# EDA Project – Part IV: End-to-End Solution Integration

Beckham Joe Roshan Francis Xavier (bf2568) · CSCI-GA.2433-001 Database Systems · Fall 2026

Part IV joins the pieces built in Parts I–III into one working solution:

* **Workflow application (`eda_app/`)** – a quote-to-policy web application (Flask) on the
  Part III PostgreSQL operational data store, accessed through the **SQLAlchemy 2.0 ORM**.
  It implements the BPMN process UC-1 … UC-9: request quote → rate → offer → application →
  rules-based underwriting (with a manual referral queue) → policy issue → billing → policy
  document in the data lake. Every activity is logged in `ods.workflow_event`.
* **Data-driven module (`datadriven/`)** – watches the data lake, registers and quality-checks
  new unstructured / semi-structured data (county health-indicator releases, claim notes),
  curates it, **re-trains the Part III models**, runs a champion/challenger gate
  (performance, fairness, stability) and promotes the winner. Approved territory factors and
  county risk scores are written to governed tables that the workflow reads on the next quote.

```
part1/  part2/  part3/        final versions of the earlier deliverables
part4/
  sql/20_part4_workflow.sql   Part IV schema additions (rules, rates, workflow log, pipeline runs, views)
  eda_app/                    models.py (ORM) · workflow.py (process + rules) · web.py (Flask) · templates/
  datadriven/                 lake.py · training.py · pipeline.py · scheduler.py
  tools/                      simulate_release.py · simulate_notes.py (new data drops)
  tests/                      smoke.py · screenshots.py (end-to-end demo) · benchmark_part4.py
  docs/                       figures, screenshots, benchmark_part4.csv, e2e_log.json
  setup_db.sh                 rebuilds the database (Part III scripts + Part IV) and bootstraps the models
```

**Hosted demo:** https://eda-insurance-project.vercel.app/

## Run it

**On a Mac, follow the step-by-step guide in [RUN_ON_MAC.md](RUN_ON_MAC.md)** (installation, database build, live demo script, troubleshooting).

```bash
pip install -r requirements.txt            # PostgreSQL 16 must be running
export PGHOST=/tmp PGUSER=postgres TZ=America/New_York
./setup_db.sh                              # ~5 min: loads 2 M claims, 600 k quotes, real CDC/BLS/Census data
python3 -m eda_app.web                     # http://localhost:5000
# optional: let the app run the lake watcher itself
EDA_SCHEDULER=1 EDA_SCAN_SECONDS=30 python3 -m eda_app.web
# or run the watcher as its own process
python3 -m datadriven.scheduler --interval 60
```

Drop new data and watch the solution react:

```bash
python3 tools/simulate_notes.py --n 3000                       # new claim notes  -> tagging, M5 re-train
python3 tools/simulate_release.py --year 2026 --scenario mild  # new release      -> re-train, auto-promote
python3 tools/simulate_release.py --year 2027 --scenario corrupt   # rejected by data-quality rules
python3 tools/simulate_release.py --year 2027 --scenario shift     # held for actuarial approval
python3 -m datadriven.pipeline scan                            # or wait for the watcher / press "Scan lake now"
python3 -m datadriven.pipeline approve <model_version_id> actuary.name
```

End-to-end demo with screenshots: `python3 tests/screenshots.py` (app must be running).
Optimisation measurements: `python3 tests/benchmark_part4.py`.

On Azure the same code runs against Azure Database for PostgreSQL Flexible Server
(`PGHOST=<server>.postgres.database.azure.com PGSSLMODE=require`) and ADLS Gen2; Part III's
`part3/azure/01_provision_and_deploy.sh` provisions those services.
