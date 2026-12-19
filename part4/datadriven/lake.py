"""Data-lake side of the data-driven module: detect, register, check and curate new data.

Two unstructured / semi-structured sources feed the solution (report section 4):

  * cdc_places   - county health-indicator releases (PLACES-format CSV, one row per county,
                   one column per measure).  New releases change the risk picture and
                   trigger re-training of M1/M2.
  * claim_notes  - free-text claim notes (JSON lines).  New notes are tagged by M5 and,
                   once enough labelled notes accumulate, M5 is re-trained.

Layout mirrors the ADLS Gen2 containers of Part II/III:
  lake/raw/<source>/ingest_date=YYYY-MM-DD/<file>      (immutable landing zone)
  lake/curated/...                                      (conformed output)
Every file is fingerprinted (SHA-256).  A file whose hash is already in
lake.dataset_version is ignored, so re-running the scan is idempotent.
"""
import hashlib
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

LAKE = Path(__file__).resolve().parents[1] / "lake"
ASSET_PLACES_RAW, ASSET_PLACES_CURATED, ASSET_NOTES_RAW = 11, 13, 131

# PLACES column -> analytics.health_measure id (the measures the models use)
PLACES_MEASURES = {
    "DIABETES": "DIABETES", "CHD": "CHD", "OBESITY": "OBESITY", "COPD": "COPD", "HIGHCHOL": "HIGHCHOL",
    "CANCER": "CANCER", "BPHIGH": "BPHIGH", "CSMOKING": "CSMOKING", "LPA": "LPA", "SLEEP": "SLEEP",
    "BINGE": "BINGE", "ACCESS2": "ACCESS2", "CHECKUP": "CHECKUP",
}
REQUIRED = ["DIABETES", "CHD", "OBESITY", "COPD", "HIGHCHOL", "CANCER", "CSMOKING", "LPA", "SLEEP", "BINGE",
            "ACCESS2", "CHECKUP"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pending_files(conn, source: str, asset_id: int):
    """Files in the RAW zone of a source that have not been registered yet."""
    root = LAKE / "raw" / source
    if not root.exists():
        return []
    known = {r[0] for r in conn.execute(text("SELECT sha256 FROM lake.dataset_version WHERE asset_id = :a"),
                                        {"a": asset_id})}
    out = []
    for p in sorted(root.glob("ingest_date=*/*")):
        if p.is_file() and not p.name.startswith("."):
            h = sha256(p)
            if h not in known:
                out.append((p, h))
    return out


def register_version(conn, asset_id, path: Path, digest, row_count, period_start=None, period_end=None) -> int:
    return conn.execute(text("""
        INSERT INTO lake.dataset_version (asset_id, period_start, period_end, row_count, sha256, storage_path)
        VALUES (:a, :ps, :pe, :n, :h, :p) RETURNING version_id"""),
        {"a": asset_id, "ps": period_start, "pe": period_end, "n": row_count, "h": digest,
         "p": "lake://" + str(path.relative_to(LAKE))}).scalar_one()


def record_dq(conn, version_id, results):
    for name, passed, value in results:
        conn.execute(text("INSERT INTO lake.dq_result (version_id, rule_name, passed, metric_value) "
                          "VALUES (:v, :r, :p, :m)"),
                     {"v": version_id, "r": name, "p": bool(passed), "m": None if value is None else float(value)})


# ------------------------------------------------------------------ PLACES releases
def read_places(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"CountyFIPS": str})
    df["CountyFIPS"] = df["CountyFIPS"].str.zfill(5)
    return df


def dq_places(conn, df: pd.DataFrame):
    """Data-quality rules for a PLACES release (results go to lake.dq_result)."""
    known = {r[0] for r in conn.execute(text("SELECT county_fips FROM ref.county"))}
    cols = [f"{m}_CrudePrev" for m in REQUIRED]
    missing_cols = [c for c in cols if c not in df.columns]
    res = [("required_measures_present", not missing_cols, len(missing_cols))]
    if missing_cols:
        return res
    vals = df[cols]
    res += [
        ("row_count_min_2500", len(df) >= 2500, len(df)),
        ("fips_known_pct_ge_99", df.CountyFIPS.isin(known).mean() >= 0.99, round(df.CountyFIPS.isin(known).mean() * 100, 2)),
        ("fips_unique", df.CountyFIPS.is_unique, df.CountyFIPS.duplicated().sum()),
        ("completeness_pct_ge_95", vals.notna().mean().min() >= 0.95, round(vals.notna().mean().min() * 100, 2)),
        ("prevalence_in_0_100", bool((vals.isna() | ((vals >= 0) & (vals <= 100))).all().all()),
         int((vals.notna() & ~((vals >= 0) & (vals <= 100))).sum().sum())),
    ]
    return res


def curate_places(conn, df: pd.DataFrame, raw_version: int, year: int):
    """RAW wide file -> CURATED long rows in analytics.geo_indicator under a new version."""
    long = df.melt(id_vars=["CountyFIPS"], value_vars=[f"{m}_CrudePrev" for m in PLACES_MEASURES],
                   var_name="col", value_name="value").dropna()
    long["measure_id"] = long.col.str.replace("_CrudePrev", "", regex=False).map(PLACES_MEASURES)
    cur_path = LAKE / "curated" / "geo_indicator" / f"places_{year}_v{raw_version}.csv"
    cur_path.parent.mkdir(parents=True, exist_ok=True)
    long[["CountyFIPS", "measure_id", "value"]].to_csv(cur_path, index=False)
    cur_version = register_version(conn, ASSET_PLACES_CURATED, cur_path, sha256(cur_path), len(long),
                                   date(year, 1, 1), date(year, 12, 31))
    conn.execute(text("INSERT INTO lake.lineage VALUES (:p, :c, 'datadriven.lake.curate_places (melt + conform)')"),
                 {"p": raw_version, "c": cur_version})
    rows = [{"v": cur_version, "y": year, "val": float(r.value), "g": r.CountyFIPS, "m": r.measure_id}
            for r in long.itertuples()]
    conn.execute(text("""INSERT INTO analytics.geo_indicator
                         (version_id, period_year, value, geo_level, geo_code, measure_id, population_group)
                         VALUES (:v, :y, :val, 'COUNTY', :g, :m, 'ALL')"""), rows)
    # feature view now reflects the newest release (non-blocking refresh, unique index exists)
    conn.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY analytics.mv_county_features"))
    return cur_version, len(long)


# ------------------------------------------------------------------ claim notes
def read_notes(path: Path) -> pd.DataFrame:
    return pd.read_json(path, lines=True, dtype={"claim_number": str})


def dq_notes(df: pd.DataFrame):
    return [("notes_not_empty", len(df) > 0, len(df)),
            ("note_text_present_pct_ge_99", df.note_text.fillna("").str.len().gt(0).mean() >= 0.99,
             round(df.note_text.fillna("").str.len().gt(0).mean() * 100, 2)),
            ("no_raw_ssn_pattern", not df.note_text.str.contains(r"\b\d{3}-\d{2}-\d{4}\b", regex=True).any(),
             int(df.note_text.str.contains(r"\b\d{3}-\d{2}-\d{4}\b", regex=True).sum()))]
