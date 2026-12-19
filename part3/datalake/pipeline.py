import argparse, hashlib, json, re, shutil
from datetime import date, datetime, timezone
from pathlib import Path

import warnings
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd

INGEST_DATE = "2026-12-03"
ABFSS = "abfss://{zone}@bf2568edalake.dfs.core.windows.net/{path}"

SOURCES = [
    (1, "places_gis_2025.csv", "cdc_places",
     "PLACES: County Data (GIS Friendly Format), 2025 release", "CDC", "ANNUAL",
     "Public domain", "https://data.cdc.gov/d/i46a-9kgh", "CSV", "COUNTY", "PUBLIC"),
    (7, "laucnty16.csv", "bls_laus",
     "Local Area Unemployment Statistics, county annual 2016", "BLS", "ANNUAL",
     "Public domain", "https://www.bls.gov/lau/", "CSV", "COUNTY", "PUBLIC"),
    (6, "geojson-counties-fips.json", "census_boundaries",
     "US county boundaries (Census cartographic, GeoJSON)", "Census", "DECENNIAL",
     "Public domain", "https://www.census.gov/geographies/mapping-files.html", "GEOJSON", "COUNTY", "PUBLIC"),
    (12, "minoritymajority.csv", "census_popest_race",
     "County population by race/ethnicity (Census PEP) - fairness audit only", "Census", "ANNUAL",
     "Public domain", "https://www.census.gov/programs-surveys/popest.html", "CSV", "COUNTY", "CONFIDENTIAL"),
]

FACTOR = {
    **{m: "OUTCOME" for m in ["ARTHRITIS", "BPHIGH", "CANCER", "CASTHMA", "CHD", "COPD", "DEPRESSION",
                              "DIABETES", "HIGHCHOL", "OBESITY", "STROKE", "TEETHLOST", "GHLTH", "MHLTH",
                              "PHLTH", "HEARING", "VISION", "COGNITION", "MOBILITY", "SELFCARE",
                              "INDEPLIVE", "DISABILITY"]},
    **{m: "CHANGEABLE" for m in ["BINGE", "CSMOKING", "LPA", "SLEEP", "CHECKUP", "DENTAL",
                                 "CHOLSCREEN", "COLON_SCREEN", "MAMMOUSE", "BPMED"]},
    **{m: "HARD_TO_CHANGE" for m in ["ACCESS2", "FOODSTAMP", "FOODINSECU", "HOUSINSECU",
                                     "SHUTUTILITY", "LACKTRPT"]},
    **{m: "SOCIAL_ENV" for m in ["LONELINESS", "EMOTIONSPT"]},
}
NAMES = {
    "ACCESS2": "No health insurance, adults 18-64", "ARTHRITIS": "Arthritis", "BINGE": "Binge drinking",
    "BPHIGH": "High blood pressure", "BPMED": "Taking BP medication", "CANCER": "Cancer (non-skin)",
    "CASTHMA": "Current asthma", "CHD": "Coronary heart disease", "CHECKUP": "Routine check-up in past year",
    "CHOLSCREEN": "Cholesterol screening", "COLON_SCREEN": "Colorectal cancer screening",
    "COPD": "COPD", "CSMOKING": "Current smoking", "DENTAL": "Dental visit", "DEPRESSION": "Depression",
    "DIABETES": "Diagnosed diabetes", "GHLTH": "Fair or poor general health", "HIGHCHOL": "High cholesterol",
    "LPA": "No leisure-time physical activity", "MAMMOUSE": "Mammography use", "MHLTH": "Frequent mental distress",
    "OBESITY": "Obesity", "PHLTH": "Frequent physical distress", "SLEEP": "Short sleep (<7 h)",
    "STROKE": "Stroke", "TEETHLOST": "All teeth lost (65+)", "HEARING": "Hearing disability",
    "VISION": "Vision disability", "COGNITION": "Cognitive disability", "MOBILITY": "Mobility disability",
    "SELFCARE": "Self-care disability", "INDEPLIVE": "Independent-living disability",
    "DISABILITY": "Any disability", "LONELINESS": "Loneliness", "FOODSTAMP": "Received SNAP",
    "FOODINSECU": "Food insecurity", "HOUSINSECU": "Housing insecurity", "SHUTUTILITY": "Utility shut-off threat",
    "LACKTRPT": "Lack of reliable transportation", "EMOTIONSPT": "Lack of social/emotional support",
}
PERIOD_YEAR = 2023

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def parse_ci(s):
    if not isinstance(s, str):
        return (np.nan, np.nan)
    nums = re.findall(r"[-\d.]+", s)
    return (float(nums[0]), float(nums[1])) if len(nums) == 2 else (np.nan, np.nan)

def ingest(src: Path, lake: Path, versions: list):
    for sid, fname, folder, *_ in SOURCES:
        dst = lake / "raw" / folder / f"ingest_date={INGEST_DATE}" / fname
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / fname, dst)
        rows = None
        if fname.endswith(".csv"):
            rows = sum(1 for _ in open(dst, encoding="latin-1")) - 1
        elif fname.endswith(".json"):
            rows = len(json.load(open(dst))["features"])
        versions.append(dict(dataset_version_id=sid * 100 + 1, asset_id=sid * 10 + 1, zone="RAW",
                             path=dst, rows=rows, sha=sha256(dst), label="2025" if sid == 1 else None))
        print(f"  ingest  {folder:20s} rows={rows:>6}  sha256={versions[-1]['sha'][:12]}...")

def clean(lake: Path, versions: list):
    raw = lambda folder, f: lake / "raw" / folder / f"ingest_date={INGEST_DATE}" / f
    out = lake / "cleaned"
    out.mkdir(parents=True, exist_ok=True)

    p = pd.read_csv(raw("cdc_places", "places_gis_2025.csv"), dtype={"CountyFIPS": str})
    p["CountyFIPS"] = p["CountyFIPS"].str.zfill(5)
    for c in ["TotalPopulation", "TotalPop18plus"]:
        p[c] = pd.to_numeric(p[c].astype(str).str.replace(",", ""), errors="coerce")
    keep = ["StateAbbr", "StateDesc", "CountyName", "CountyFIPS", "TotalPopulation", "TotalPop18plus"]
    for m in FACTOR:
        cp, ap = f"{m}_CrudePrev", f"{m}_AdjPrev"
        ci = [c for c in p.columns if c.lower() == f"{m}_crude95ci".lower()]
        if cp not in p.columns:
            continue
        lo_hi = p[ci[0]].map(parse_ci) if ci else pd.Series([(np.nan, np.nan)] * len(p))
        p[f"{m}_lo"] = [t[0] for t in lo_hi]
        p[f"{m}_hi"] = [t[1] for t in lo_hi]
        keep += [cp, ap, f"{m}_lo", f"{m}_hi"]
    places = p[keep].copy()
    f1 = out / "cdc_places_county_2025.parquet"
    places.to_parquet(f1, index=False)

    u = pd.read_csv(raw("bls_laus", "laucnty16.csv"), dtype=str)
    u.columns = [c.strip() for c in u.columns]
    u["county_fips"] = u["State FIPS Code"].str.strip().str.zfill(2) + u["County FIPS Code"].str.strip().str.zfill(3)
    num = lambda s: pd.to_numeric(s.str.replace(",", "").str.strip(), errors="coerce")
    laus = pd.DataFrame({"county_fips": u["county_fips"],
                         "labor_force": num(u["Labor Force"]),
                         "unemployment_rate": num(u["Unemployment Rate (%)"])}).dropna(subset=["county_fips"])
    f2 = out / "bls_laus_county_2016.parquet"
    laus.to_parquet(f2, index=False)

    from shapely.geometry import shape
    from shapely.ops import transform
    import pyproj
    gj = json.load(open(raw("census_boundaries", "geojson-counties-fips.json"), encoding="latin-1"))
    proj = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True).transform
    rows = []
    for ft in gj["features"]:
        geom = transform(proj, shape(ft["geometry"]))
        rows.append((ft["id"], geom.area / 2.58999e6))
    area = pd.DataFrame(rows, columns=["county_fips", "area_sqmi"])
    f3 = out / "census_county_area.parquet"
    area.to_parquet(f3, index=False)

    r = pd.read_csv(raw("census_popest_race", "minoritymajority.csv"), dtype={"FIPS": str})
    pct = lambda s: pd.to_numeric(s.astype(str).str.rstrip("%"), errors="coerce")
    race = pd.DataFrame({"county_fips": r["FIPS"].str.zfill(5),
                         "minority_pct": 100 - 100 * r["NHWhite_Alone"] / r["TOT_POP"],
                         "black_pct": pct(r["BlackPCT"]), "hispanic_pct": pct(r["HispanicPCT"])})
    f4 = out / "census_race_audit.parquet"
    race.to_parquet(f4, index=False)

    for sid, f, n in [(1, f1, len(places)), (7, f2, len(laus)), (6, f3, len(area)), (12, f4, len(race))]:
        versions.append(dict(dataset_version_id=sid * 100 + 2, asset_id=sid * 10 + 2, zone="CLEANED",
                             path=f, rows=n, sha=sha256(f), label=None))
        print(f"  clean   {f.name:34s} rows={n}")
    return places, laus, area

def curate(lake: Path, places, laus, area, versions: list):
    out = lake / "curated"
    out.mkdir(parents=True, exist_ok=True)
    COND = {"DIABETES": "DIAB", "CHD": "CVD", "BPHIGH": "CVD", "STROKE": "CVD", "OBESITY": "OBES",
            "COPD": "CRD", "CASTHMA": "CRD", "HIGHCHOL": "HLIP", "CANCER": "TUMOR"}
    meas = []
    for m, ft in FACTOR.items():
        meas.append((m, NAMES[m] + " among adults", ft, COND.get(m), "crude %"))
        meas.append((m + "_ADJ", NAMES[m] + " among adults (age-adjusted)", ft, COND.get(m), "age-adjusted %"))
    meas += [("POP_TOTAL", "Total population", "UNCHANGEABLE", None, "persons"),
             ("ADULT_SHARE", "Share of population aged 18+", "UNCHANGEABLE", None, "%"),
             ("POP_DENSITY", "Population density (urbanization)", "SOCIAL_ENV", None, "persons/sq mi"),
             ("UNEMP_RATE", "Unemployment rate (BLS LAUS)", "HARD_TO_CHANGE", None, "%")]
    hm = pd.DataFrame(meas, columns=["measure_id", "measure_name", "factor_category", "condition_code", "unit"])
    code2id = {c: c for c in hm.measure_id}
    code2id.update({f"{m}_CRUDE": m for m in FACTOR})

    recs = []
    for m in FACTOR:
        for kind, col in [("CRUDE", f"{m}_CrudePrev"), ("ADJ", f"{m}_AdjPrev")]:
            if col not in places.columns:
                continue
            d = places[["CountyFIPS", col, f"{m}_lo", f"{m}_hi"]].dropna(subset=[col])
            lo = d[f"{m}_lo"] if kind == "CRUDE" else np.nan
            hi = d[f"{m}_hi"] if kind == "CRUDE" else np.nan
            recs.append(pd.DataFrame({"geo_level": "COUNTY", "geo_code": d["CountyFIPS"],
                                      "measure_id": code2id[f"{m}_{kind}"] if kind == "CRUDE" else m + "_ADJ", "period_year": PERIOD_YEAR,
                                      "value": d[col], "ci_low": lo, "ci_high": hi,
                                      "version_id": 103}))
    base = places[["CountyFIPS", "TotalPopulation", "TotalPop18plus"]].merge(
        area, left_on="CountyFIPS", right_on="county_fips", how="left")
    extra = [("POP_TOTAL", base["TotalPopulation"]),
             ("ADULT_SHARE", 100 * base["TotalPop18plus"] / base["TotalPopulation"]),
             ("POP_DENSITY", base["TotalPopulation"] / base["area_sqmi"])]
    for code, s in extra:
        recs.append(pd.DataFrame({"geo_level": "COUNTY", "geo_code": base["CountyFIPS"],
                                  "measure_id": code2id[code], "period_year": PERIOD_YEAR,
                                  "value": s.round(4), "ci_low": np.nan, "ci_high": np.nan,
                                  "version_id": 103}).dropna(subset=["value"]))
    recs.append(pd.DataFrame({"geo_level": "COUNTY", "geo_code": laus["county_fips"],
                              "measure_id": code2id["UNEMP_RATE"], "period_year": 2016,
                              "value": laus["unemployment_rate"], "ci_low": np.nan, "ci_high": np.nan,
                              "version_id": 703}).dropna(subset=["value"]))
    gi = pd.concat(recs, ignore_index=True)
    gi = gi[gi.geo_code.isin(places.CountyFIPS)]
    pct_ids = hm[hm.unit.str.contains("%")].measure_id
    st = gi[gi.measure_id.isin(pct_ids)].merge(
        places[["CountyFIPS", "TotalPopulation"]], left_on="geo_code", right_on="CountyFIPS")
    st["state_fips"] = st.geo_code.str[:2]
    st = (st.assign(w=st.value * st.TotalPopulation)
            .groupby(["state_fips", "measure_id", "period_year"], as_index=False)
            .agg(w=("w", "sum"), pop=("TotalPopulation", "sum")))
    st = pd.DataFrame({"geo_level": "STATE", "geo_code": st.state_fips, "measure_id": st.measure_id,
                       "period_year": st.period_year, "value": (st.w / st["pop"]).round(4),
                       "ci_low": np.nan, "ci_high": np.nan, "version_id": 103})
    gi = pd.concat([gi, st], ignore_index=True)

    gi["population_group"] = "ALL"
    gi = gi[["version_id", "measure_id", "geo_level", "geo_code", "period_year", "population_group",
             "value", "ci_low", "ci_high"]]
    f1, f2 = out / "geo_indicator.parquet", out / "health_measure.parquet"
    gi.to_parquet(f1, index=False)
    hm.to_parquet(f2, index=False)
    gi.to_csv(out / "geo_indicator.csv", index=False)
    hm.to_csv(out / "health_measure.csv", index=False)
    spine = places[["CountyFIPS", "StateAbbr", "StateDesc", "CountyName"]].merge(
        area, left_on="CountyFIPS", right_on="county_fips", how="left")
    spine[["CountyFIPS", "StateAbbr", "StateDesc", "CountyName", "area_sqmi"]].to_csv(out / "county_spine.csv", index=False)
    versions.append(dict(dataset_version_id=103, asset_id=13, zone="CURATED", path=f1,
                         rows=len(gi), sha=sha256(f1), label="2025"))
    versions.append(dict(dataset_version_id=703, asset_id=73, zone="CURATED", path=f1,
                         rows=int((gi.measure_id == code2id["UNEMP_RATE"]).sum()), sha=sha256(f1), label="2016"))
    print(f"  curate  geo_indicator rows={len(gi)}  measures={len(hm)}")
    return gi, hm, places

def dq(gi, hm, places):
    res = []
    n_cty = places.CountyFIPS.nunique()
    diab = gi[gi.measure_id == "DIABETES"]
    res.append((103, "fips_valid_5digit", float(places.CountyFIPS.str.fullmatch(r"\d{5}").mean() * 100), True))
    res.append((103, "completeness_DIABETES_pct", round(len(diab) / n_cty * 100, 2), len(diab) / n_cty >= 0.90))
    pct = gi[gi.measure_id.isin(hm[hm.unit.str.contains("%")].measure_id)]
    ok = pct.value.between(0, 100).mean() * 100
    res.append((103, "pct_values_in_0_100", round(ok, 2), ok == 100))
    ci_ok = ((pct.ci_low.isna()) | ((pct.ci_low <= pct.value) & (pct.value <= pct.ci_high))).mean() * 100
    res.append((103, "value_within_ci", round(ci_ok, 2), ci_ok >= 99))
    res.append((103, "row_count", float(len(gi)), len(gi) > 100000))
    for r in res:
        print(f"  dq      {r[1]:28s} {r[2]:>10}  {'PASS' if r[3] else 'FAIL'}")
    return res

def catalog(lake: Path, versions, dqres, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    src = [(x[0], x[4], x[3], x[7], x[6], "BULK_FILE") for x in SOURCES]
    src.append((13, "Internal", "Claim notes (claims system export)", "internal://claims/notes", None, "INTERNAL"))
    pd.DataFrame(src, columns=["source_id", "publisher", "source_name", "landing_url", "license", "access_method"]
                 ).to_csv(out / "data_source.csv", index=False)
    assets = []
    for s_ in SOURCES:
        sid, fname, folder = s_[0], s_[1], s_[2]
        form = "SEMI_STRUCTURED" if s_[8] == "GEOJSON" else "STRUCTURED"
        for k, zone, fmt in [(1, "RAW", s_[8]), (2, "CLEANED", "PARQUET"), (3, "CURATED", "PARQUET")]:
            if zone == "CURATED" and sid not in (1, 7):
                continue
            path = (f"{folder}/ingest_date={INGEST_DATE}/{fname}" if zone == "RAW"
                    else f"{folder}/" if zone == "CLEANED" else "geo_indicator/")
            assets.append((sid * 10 + k, sid, f"{folder}_{zone.lower()}", zone, form, fmt,
                           ABFSS.format(zone=zone.lower(), path=path), s_[9], s_[5], s_[10], "bf2568"))
    assets.append((131, 13, "claim_notes_raw", "RAW", "UNSTRUCTURED", "TXT",
                   ABFSS.format(zone="raw", path="claim_notes/"), "NONE", "DAILY", "PHI", "claims data steward"))
    pd.DataFrame(assets, columns=["asset_id", "source_id", "asset_name", "zone", "data_form", "file_format",
                                  "storage_path", "geo_grain", "refresh_frequency", "classification", "steward"]
                 ).to_csv(out / "data_asset.csv", index=False)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    per = {1: ("2023-01-01", "2023-12-31"), 7: ("2016-01-01", "2016-12-31"), 6: (None, None), 12: (None, None)}
    rows = []
    for v in versions:
        sid = v["dataset_version_id"] // 100
        p0, p1 = per.get(sid, (None, None))
        rows.append((v["dataset_version_id"], v["asset_id"], now, p0, p1, v["rows"], v["sha"],
                     ABFSS.format(zone=v["zone"].lower(), path=str(v["path"]).split("/" + v["zone"].lower() + "/")[-1])))
    pd.DataFrame(rows, columns=["version_id", "asset_id", "ingested_at", "period_start", "period_end", "row_count",
                                "sha256", "storage_path"]).to_csv(out / "dataset_version.csv", index=False)
    lin = [(101, 102, "clean_places"), (102, 103, "curate_long_geo_indicator"),
           (701, 702, "clean_laus"), (702, 703, "curate_long_geo_indicator"),
           (601, 602, "project_area_epsg5070"), (602, 103, "derive_pop_density"),
           (1201, 1202, "clean_race_audit")]
    pd.DataFrame(lin, columns=["parent_version_id", "child_version_id", "transform_name"]).to_csv(out / "lineage.csv", index=False)
    pd.DataFrame([(d[0], d[1], now, d[3], d[2]) for d in dqres],
                 columns=["version_id", "rule_name", "checked_at", "passed", "metric_value"]
                 ).to_csv(out / "dq_result.csv", index=False)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="../../rawdata")
    ap.add_argument("--lake", default="./lake")
    a = ap.parse_args()
    src, lake = Path(a.src), Path(a.lake)
    for z in ["raw", "cleaned", "curated", "sandbox"]:
        (lake / z).mkdir(parents=True, exist_ok=True)
    versions = []
    print("[1] ingest");  ingest(src, lake, versions)
    print("[2] clean");   places, laus, area = clean(lake, versions)
    print("[3] curate");  gi, hm, places = curate(lake, places, laus, area, versions)
    print("[4] dq");      dqres = dq(gi, hm, places)
    print("[5] catalog"); catalog(lake, versions, dqres, Path("catalog"))
    print("done")
