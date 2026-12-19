# Running the Part IV solution locally on macOS (step by step)

Tested setup: macOS on Apple silicon, Homebrew, PostgreSQL 16, Python 3.13.
Time needed: about 15 minutes the first time (most of it is the database load).

---

## 1. One-time installation

Open the Terminal (or the VS Code terminal) and run:

```bash
# Homebrew (skip if `brew --version` already works)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# PostgreSQL 16 and Python 3.13
brew install postgresql@16 python@3.13
brew services start postgresql@16

# make the PostgreSQL 16 commands (psql, ...) available in every new terminal
echo 'export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
psql --version          # should print: psql (PostgreSQL) 16.x
```

## 2. Python environment

Go to the `part4` folder of the repository (adjust the path to where you cloned it):

```bash
cd ~/path/to/eda-insurance-project/part4
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium     # only needed to re-create the screenshots
```

## 3. Build the database (about 4-5 minutes)

```bash
source env.sh            # sets PGHOST, PGUSER (your Mac user name), PGDATABASE, TZ
./setup_db.sh
```

`setup_db.sh` creates the database `eda`, runs the Part III physical scripts
(`part3/physical/10, 14, 11, 12, 13`), runs the Part IV migration
(`sql/20_part4_workflow.sql`) and trains the first champion models.
It ends with `database ready - start the app with: python3 -m eda_app.web`.

## 4. Start the application

```bash
source .venv/bin/activate && source env.sh     # in every new terminal
python -m eda_app.web
```

Open **http://localhost:5000** in a browser. Stop the app with `Ctrl+C`.

To let the app watch the data lake by itself, start it with
`EDA_SCHEDULER=1 EDA_SCAN_SECONDS=30 python -m eda_app.web`.

---

## 5. Live demo script (about 10 minutes)

Keep the app running in one terminal and use a second terminal
(`source .venv/bin/activate && source env.sh` first) for the data drops.

| Step | What to do | What it shows |
|---|---|---|
| 1 | Open **Dashboard** | KPIs, champion models, quote funnel by risk tier |
| 2 | **New quote**: any name, DOB 1988-03-14, tax ID 555-01-7788, ZIP **17875** (Harris County, TX), plan AH01, 50,000 → *Rate my quote* | UC-1..UC-3: base rate × approved territory factor, model version, county risk card |
| 3 | *Accept offer* → *Submit application* (no conditions) | AUTO_APPROVE → policy issued; open the policy link (UC-7..UC-9) |
| 4 | **New quote**: DOB 1969-07-22, tax ID 555-02-4411, ZIP **10093** (Greene County, AL), channel AGENT, sitcode 17, plan AH02 + rider AH02R1 → accept → tick *Diabetes* → submit | Rules R05–R08 fire → REFER |
| 5 | **Underwriting queue** → add a note → *Approve* | UC-6a, policy issued, full case timeline |
| 6 | Second terminal: `python tools/simulate_notes.py --n 3000` and `python tools/simulate_release.py --year 2026 --scenario mild` | New unstructured data land in `lake/raw/` |
| 7 | **Insights & models** → *Scan lake now* | Quality checks, re-training, gate → automatic promotion; M5 re-trained on the notes |
| 8 | Repeat the quote of step 2 (same tax ID) | Same customer, new model version and factor |
| 9 | `python tools/simulate_release.py --year 2027 --scenario corrupt` → *Scan lake now* → open the newest run | Rejected by the data-quality rules, models unchanged |
| 10 | `python tools/simulate_release.py --year 2027 --scenario shift` → *Scan lake now* | Gate holds the candidate (district factor moves > 5 %) |
| 11 | *Approve & promote* on the Insights page, then repeat the quote of step 2 | Actuary approval; the TX price rises |

Command-line equivalents: `python -m datadriven.pipeline scan` and
`python -m datadriven.pipeline approve <model_version_id> <name>`.

## 6. How the screenshots in the report were made

The figures in section 5.2 of the report were produced by `tests/screenshots.py`.
The script drives this same application in a headless Chrome browser and performs
the demo steps above, taking a screenshot after each one. To re-create them on a
freshly built database:

```bash
./setup_db.sh                       # fresh database (terminal 1)
python -m eda_app.web               # keep running (terminal 1)
python tests/screenshots.py         # terminal 2 -> docs/screenshots/*.png, docs/e2e_log.json
python tests/benchmark_part4.py     # -> docs/benchmark_part4.csv (Tables 9 and 10)
```

## 7. Common problems

| Message | Fix |
|---|---|
| `psql: command not found` | Run the `export PATH=...postgresql@16...` line from step 1, or open a new terminal |
| `connection to server on socket "/tmp/.s.PGSQL.5432" failed` | `brew services start postgresql@16` |
| `role "postgres" does not exist` | You forgot `source env.sh` (it sets PGUSER to your Mac user name) |
| `ModuleNotFoundError` | Activate the environment: `source .venv/bin/activate` |
| Port 5000 already in use (AirPlay Receiver on macOS) | `PORT=5050 python -m eda_app.web` and open http://localhost:5050, or turn off AirPlay Receiver in System Settings → General → AirDrop & Handoff |
| Start again from a clean state | `./setup_db.sh` rebuilds everything |
