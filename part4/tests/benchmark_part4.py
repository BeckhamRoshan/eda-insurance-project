"""Part IV query and ORM optimisation measurements (report section 5.4).

    python tests/benchmark_part4.py      -> docs/benchmark_part4.csv

A. Workflow queries: each runs 7 times; median time and blocks read come from
   EXPLAIN (ANALYZE, BUFFERS) of the SQL the application sends.
B. ORM loading strategies on the underwriting queue: lazy loading (N+1) versus the
   eager loading used in eda_app/web.py.  Statements are counted with an engine event.
C. Unit-of-work batching: ORM bulk insert of 2,000 workflow events vs row-by-row flushes.
"""
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy import insert, select, text  # noqa: E402
from sqlalchemy.orm import joinedload, selectinload  # noqa: E402

from eda_app.db import SessionLocal, StatementCounter, engine  # noqa: E402
from eda_app.models import Application, Quote, WorkflowEvent  # noqa: E402

OUT = ROOT / "docs" / "benchmark_part4.csv"


def explain(conn, sql, params, runs=7):
    times, plan = [], None
    for _ in range(runs):
        plan = conn.execute(text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql), params).scalar()
        times.append(plan[0]["Execution Time"])
    top = plan[0]["Plan"]
    blocks = top.get("Shared Hit Blocks", 0) + top.get("Shared Read Blocks", 0)

    def nodes(n):
        yield n
        for c in n.get("Plans", []):
            yield from nodes(c)
    access = sorted({f'{n["Node Type"]}' + (f' {n["Index Name"]}' if "Index Name" in n else "") for n in nodes(top)
                     if "Scan" in n["Node Type"]})
    return round(statistics.median(times), 3), blocks, "; ".join(access)


def main():
    rows = []
    with engine.connect() as c:
        tok = c.execute(text("SELECT tax_id_token FROM ods.party WHERE party_id = 123456")).scalar()
        county = "01063"
        Q = {
            "W1 applicant by token (hash index)":
                ("SELECT * FROM ods.party WHERE tax_id_token = :t", {"t": tok}),
            "W6b current territory factor (PK backward scan, LIMIT 1)":
                ("""SELECT factor, effective_date, model_version_id FROM analytics.rating_factor
                    WHERE product_code = 'AH02' AND territory_id = 1013 AND approved AND effective_date <= current_date
                    ORDER BY effective_date DESC LIMIT 1""", {}),
            "W6c county risk of champion models (PK)":
                ("""SELECT * FROM analytics.county_risk_score s JOIN analytics.model_version m USING (model_version_id)
                    WHERE s.county_fips = :c AND m.champion""", {"c": county}),
            "W9 referral queue, newest 25 (partial index on REFER)":
                ("""SELECT * FROM ods.application WHERE uw_decision = 'REFER' ORDER BY submitted_at DESC LIMIT 25""", {}),
            "W10 case timeline (ix_wf_case)":
                ("""SELECT * FROM ods.workflow_event WHERE case_type = 'QUOTE' AND case_id = '600001' ORDER BY occurred_at""", {}),
            "W11 accumulation check for a party (ix_quote_party + partition keys)":
                ("""SELECT coalesce(sum(ql.coverage_amount), 0) FROM ods.application a
                    JOIN ods.quote q ON q.quote_id = a.quote_id AND q.requested_at = a.quote_requested_at
                    JOIN ods.quote_line ql ON ql.quote_id = q.quote_id AND ql.requested_at = q.requested_at
                    WHERE q.prospect_party_id = 305001 AND a.contract_number IS NOT NULL""", {}),
            "W12 dashboard funnel from mv_quote_funnel (denormalised)":
                ("""SELECT risk_tier, sum(quotes), sum(accepted) FROM analytics.mv_quote_funnel GROUP BY 1""", {}),
            "W12b same funnel computed on base tables":
                ("""SELECT crs.risk_tier, count(*), count(*) FILTER (WHERE q.status = 'ACCEPTED') FROM ods.quote q
                    LEFT JOIN analytics.county_risk_score crs ON crs.county_fips = q.county_fips
                     AND crs.model_version_id = (SELECT model_version_id FROM analytics.model_version
                                                 WHERE model_name = 'county_high_chronic_burden' AND champion)
                    GROUP BY 1""", {}),
        }
        for name, (sql, p) in Q.items():
            ms, blocks, access = explain(c, sql, p)
            rows.append(["query", name, ms, blocks, access])
            print(f"{name:65s} {ms:9.3f} ms {blocks:8d} blocks  {access}")

    # B. ORM loading strategies on the underwriting page (25 applications)
    base = select(Application).where(Application.uw_decision == "REFER").order_by(Application.submitted_at.desc()).limit(25)
    for label, stmt in [
        ("ORM lazy loading (N+1)", base),
        ("ORM eager loading (joinedload + selectinload)",
         base.options(joinedload(Application.quote).joinedload(Quote.prospect),
                      joinedload(Application.quote).joinedload(Quote.county),
                      joinedload(Application.quote).selectinload(Quote.lines))),
    ]:
        times, counts = [], []
        for _ in range(5):
            with SessionLocal() as s, StatementCounter() as sc:
                t0 = time.perf_counter()
                apps = s.scalars(stmt).unique().all()
                for a in apps:      # what the template touches
                    _ = (a.quote.prospect.name, a.quote.county.county_name, [l.product.name for l in a.quote.lines])
                times.append((time.perf_counter() - t0) * 1000)
                counts.append(sc.count)
        rows.append(["orm", label, round(statistics.median(times), 2), counts[-1], "SQL statements per page"])
        print(f"{label:65s} {statistics.median(times):9.2f} ms {counts[-1]:5d} statements")

    # C. batching 2,000 inserts
    for label in ["ORM add() + flush per row", "ORM bulk insert (insertmanyvalues)"]:
        with SessionLocal() as s, StatementCounter() as sc:
            t0 = time.perf_counter()
            if label.startswith("ORM add"):
                for i in range(2000):
                    s.add(WorkflowEvent(case_type="PIPELINE", case_id="bench", activity="bench", actor="bench"))
                    s.flush()
            else:
                s.execute(insert(WorkflowEvent), [dict(case_type="PIPELINE", case_id="bench", activity="bench",
                                                       actor="bench") for _ in range(2000)])
            ms = (time.perf_counter() - t0) * 1000
            s.rollback()
        rows.append(["orm", label, round(ms, 1), sc.count, "2,000 rows, statements sent"])
        print(f"{label:65s} {ms:9.1f} ms {sc.count:5d} statements")

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "item", "median_ms", "blocks_or_statements", "access_path_or_note"])
        w.writerows(rows)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
