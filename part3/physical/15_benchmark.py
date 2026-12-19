import json, os, statistics, subprocess, csv

PSQL = ["psql", "-h", os.environ.get("PGHOST", "/tmp"), "-U", os.environ.get("PGUSER", "postgres"),
        "-d", os.environ.get("PGDATABASE", "eda"), "-X", "-q", "-t", "-A"]

def run(sql):
    r = subprocess.run(PSQL + ["-c", sql], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return r.stdout.strip()

def explain(sql):
    out = run("SET max_parallel_workers_per_gather = 0; EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql)
    j = json.loads(out[out.index("["):])[0]
    return j

def node_summary(plan, depth=0, acc=None):
    acc = [] if acc is None else acc
    nt = plan["Node Type"]
    extra = plan.get("Index Name") or plan.get("Relation Name") or ""
    acc.append("  " * depth + f"{nt} {extra}".strip())
    for p in plan.get("Plans", []):
        node_summary(p, depth + 1, acc)
    return acc

def scan_types(plan, acc=None):
    acc = set() if acc is None else acc
    if "Scan" in plan["Node Type"] or plan["Node Type"] in ("Append",):
        acc.add(plan["Node Type"])
    for p in plan.get("Plans", []):
        scan_types(p, acc)
    return acc

token = run("SELECT tax_id_token FROM ods.party WHERE party_id = 123457")
pid = 98765
contract = run("SELECT contract_number FROM ods.claim WHERE claim_date >= '2025-01-01' "
               "GROUP BY 1 ORDER BY count(*) DESC LIMIT 1")
county = "36061"

W = {
 "W1 Applicant look-up by tax-id token (UC-2)": (
   f"SELECT party_id, name FROM p2.party WHERE tax_id_token = '{token}'",
   f"SELECT party_id, name FROM ods.party WHERE tax_id_token = '{token}'",
   "hash index"),
 "W2 Agent name search 'Smith 12345' (UC-1)": (
   "SELECT party_id, name FROM p2.party WHERE name ILIKE '%smith 12345%'",
   "SELECT party_id, name FROM ods.party WHERE name ILIKE '%smith 12345%'",
   "GIN trigram index"),
 "W3 Customer's active policies (portal)": (
   f"SELECT contract_number, benefit_seq, role FROM p2.party_role WHERE party_id = {pid} AND end_date IS NULL",
   f"SELECT contract_number, benefit_seq, role FROM ods.party_role WHERE party_id = {pid} AND end_date IS NULL",
   "covering partial index (index-only scan)"),
 "W4 Claims of one contract since 2025 (examiner)": (
   f"SELECT claim_number, claim_date, amount_claimed, status FROM p2.claim WHERE contract_number = '{contract}' AND claim_date >= '2025-01-01' ORDER BY claim_date DESC",
   f"SELECT claim_number, claim_date, amount_claimed, status FROM ods.claim WHERE contract_number = '{contract}' AND claim_date >= '2025-01-01' ORDER BY claim_date DESC",
   "partition pruning + composite index"),
 "W5 Q1-2025 paid-claims total (finance)": (
   "SELECT count(*), sum(amount_paid) FROM p2.claim WHERE claim_date BETWEEN '2025-01-01' AND '2025-03-31'",
   "SELECT count(*), sum(amount_paid) FROM ods.claim WHERE claim_date BETWEEN '2025-01-01' AND '2025-03-31'",
   "partition pruning + BRIN"),
 "W6 County rating features at quote time (UC-3)": (
   f"""SELECT max(value) FILTER (WHERE measure_id='DIABETES') diab, max(value) FILTER (WHERE measure_id='CHD') chd,
              max(value) FILTER (WHERE measure_id='CSMOKING') smoke, max(value) FILTER (WHERE measure_id='LPA') lpa
       FROM p2.geo_indicator WHERE geo_level='COUNTY' AND geo_code='{county}'""",
   f"SELECT diabetes, chd, smoking, inactivity FROM analytics.mv_county_features WHERE county_fips='{county}'",
   "materialized view + unique index"),
 "W7 Diabetes claims by county, 2025 (actuarial)": (
   """SELECT a.county_fips, count(*), sum(c.amount_paid)
      FROM p2.claim c JOIN p2.claim_diagnosis d ON d.claim_number=c.claim_number AND d.is_primary
      JOIN p2.party_address pa ON pa.party_id=c.claimant_party_id AND pa.end_date IS NULL
      JOIN p2.address a ON a.address_id=pa.address_id
      WHERE d.icd10_category IN ('E10','E11') AND c.claim_date >= '2025-01-01' AND c.claim_date < '2026-01-01'
      GROUP BY 1""",
   """SELECT county_fips, sum(claim_count), sum(amount_paid) FROM analytics.mv_claims_county_month
      WHERE condition_code='DIAB' AND claim_month >= '2025-01-01' AND claim_month < '2026-01-01' GROUP BY 1""",
   "materialized view (nightly)"),
 "W7b same as W7 on base tables (no MV)": (
   """SELECT a.county_fips, count(*), sum(c.amount_paid)
      FROM p2.claim c JOIN p2.claim_diagnosis d ON d.claim_number=c.claim_number AND d.is_primary
      JOIN p2.party_address pa ON pa.party_id=c.claimant_party_id AND pa.end_date IS NULL
      JOIN p2.address a ON a.address_id=pa.address_id
      WHERE d.icd10_category IN ('E10','E11') AND c.claim_date >= '2025-01-01' AND c.claim_date < '2026-01-01'
      GROUP BY 1""",
   """SELECT a.county_fips, count(*), sum(c.amount_paid)
      FROM ods.claim c JOIN ods.claim_diagnosis d ON d.claim_number=c.claim_number AND d.claim_date=c.claim_date AND d.is_primary
      JOIN ods.party_address pa ON pa.party_id=c.claimant_party_id AND pa.end_date IS NULL
      JOIN ref.address a ON a.address_id=pa.address_id
      WHERE d.icd10_category IN ('E10','E11') AND c.claim_date >= '2025-01-01' AND c.claim_date < '2026-01-01'
      GROUP BY 1""",
   "co-partitioning + partial index"),
 "W8 Benefits of 2,000 consecutive contracts (billing run)": (
   "SELECT contract_number, benefit_seq, annual_premium FROM p2.contract_benefit WHERE contract_number BETWEEN 'P000100000' AND 'P000101999'",
   "SELECT contract_number, benefit_seq, annual_premium FROM ods.contract_benefit WHERE contract_number BETWEEN 'P000100000' AND 'P000101999'",
   "CLUSTER on primary key"),
}

rows, plans = [], []
for name, (q_base, q_phys, technique) in W.items():
    res = {}
    for label, q in [("baseline", q_base), ("physical", q_phys)]:
        times, j = [], None
        for _ in range(7):
            j = explain(q)
            times.append(j["Execution Time"])
        p = j["Plan"]
        bufs = p.get("Shared Hit Blocks", 0) + p.get("Shared Read Blocks", 0)
        res[label] = (statistics.median(times), bufs, ", ".join(sorted(scan_types(p))))
        plans.append(f"===== {name} [{label}]  median {statistics.median(times):.3f} ms, buffers {bufs}\n"
                     + q.strip() + "\n" + "\n".join(node_summary(p)) + "\n")
    b, f = res["baseline"], res["physical"]
    rows.append([name, technique, round(b[0], 3), round(f[0], 3), round(b[0] / f[0], 1) if f[0] else None,
                 b[1], f[1], b[2], f[2]])
    print(f"{name:55s} {b[0]:9.3f} ms -> {f[0]:8.3f} ms  (x{b[0]/f[0]:.1f})  buf {b[1]} -> {f[1]}")

with open("benchmark_results.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["query", "technique", "baseline_ms", "physical_ms", "speedup", "baseline_buffers",
                "physical_buffers", "baseline_scans", "physical_scans"])
    w.writerows(rows)
open("benchmark_plans.txt", "w").write("\n".join(plans))

storage_sql = {
  "claim heap+toast (all partitions)": ("pg_table_size('p2.claim')",
      "(SELECT sum(pg_table_size(inhrelid)) FROM pg_inherits WHERE inhparent='ods.claim'::regclass)"),
  "avg stored claim row (bytes)": ("(SELECT avg(pg_column_size(c.*))::numeric(6,1) FROM p2.claim c)",
                                   "(SELECT avg(pg_column_size(c.*))::numeric(6,1) FROM ods.claim c)"),
  "claim pages (8 KB blocks)": ("(SELECT relpages FROM pg_class WHERE oid='p2.claim'::regclass)",
      "(SELECT sum(relpages) FROM pg_class WHERE oid IN (SELECT inhrelid FROM pg_inherits WHERE inhparent='ods.claim'::regclass))"),
  "claim_date index (B-tree vs BRIN)": ("pg_relation_size('p2.claim_claim_date_idx')",
      "(SELECT sum(pg_relation_size(inhrelid)) FROM pg_inherits WHERE inhparent='ods.ix_claim_date_brin'::regclass)"),
  "tax_id_token index (B-tree vs hash)": ("pg_relation_size('p2.party_tax_id_token_key')", "pg_relation_size('ods.ix_party_token_hash')"),
  "party_role current-roles index": ("pg_relation_size('p2.party_role_party_id_idx')", "pg_relation_size('ods.ix_party_role_current')"),
}
with open("storage_results.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["item", "baseline", "physical"])
    for k, (a, b) in storage_sql.items():
        va, vb = run(f"SELECT {a}"), run(f"SELECT {b}")
        w.writerow([k, va, vb])
        print(f"{k:40s} {va:>14} {vb:>14}")
