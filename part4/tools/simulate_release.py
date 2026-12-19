import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eda_app.db import engine
from datadriven.lake import LAKE, PLACES_MEASURES

SCENARIOS = {
    "mild":  {"national": {"DIABETES": 0.25, "OBESITY": 0.4, "CSMOKING": -0.4, "LPA": 0.3, "ACCESS2": 0.2, "CHECKUP": 0.3},
              "regional": {}, "noise": 0.15},
    "shift": {"national": {"DIABETES": 0.3, "OBESITY": 0.5, "CSMOKING": -0.3, "LPA": 0.4},
              "regional": {("TX", "NM", "AZ", "OK"): {"ACCESS2": 4.0, "LPA": 3.0, "DIABETES": 1.6, "CSMOKING": 1.5},
                           ("WV", "KY", "MS", "AL"): {"LPA": 2.5, "CSMOKING": 2.0, "DIABETES": 1.0}},
              "noise": 0.2},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--scenario", choices=list(SCENARIOS) + ["corrupt"], default="mild")
    ap.add_argument("--seed", type=int, default=2433)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed + a.year)
    base = pd.read_sql("""SELECT gi.geo_code AS "CountyFIPS", s.state_code AS "StateAbbr", c.county_name AS "CountyName",
                                 gi.measure_id, gi.value
                          FROM analytics.geo_indicator gi JOIN ref.county c ON c.county_fips = gi.geo_code
                          JOIN ref.state s ON s.state_fips = c.state_fips
                          WHERE gi.geo_level = 'COUNTY' AND gi.version_id = 103 AND gi.measure_id = ANY(%(m)s)""",
                       engine, params={"m": list(PLACES_MEASURES)})
    wide = base.pivot_table(index=["CountyFIPS", "StateAbbr", "CountyName"], columns="measure_id", values="value").reset_index()
    wide = wide.dropna(subset=["DIABETES"])
    sc = SCENARIOS.get(a.scenario, SCENARIOS["mild"])
    for m in PLACES_MEASURES:
        wide[m] = wide[m] + sc["national"].get(m, 0) + rng.normal(0, sc["noise"], len(wide))
    for states, shifts in sc["regional"].items():
        mask = wide.StateAbbr.isin(states)
        for m, d in shifts.items():
            wide.loc[mask, m] += d
    for m in PLACES_MEASURES:
        wide[m] = wide[m].clip(0, 100).round(1)
    out = wide.rename(columns={m: f"{m}_CrudePrev" for m in PLACES_MEASURES})
    out.insert(0, "Year", a.year)
    if a.scenario == "corrupt":
        out = out.drop(columns=["CHECKUP_CrudePrev"]).head(1800)
    folder = LAKE / "raw" / "cdc_places" / f"ingest_date={date.today():%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"places_county_{a.year}_{a.scenario}.csv"
    out.to_csv(path, index=False)
    print(f"wrote {path.relative_to(ROOT)} ({len(out)} counties)")


if __name__ == "__main__":
    main()
