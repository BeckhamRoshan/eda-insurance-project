"""End-to-end demonstration through the browser; writes docs/screenshots/*.png and docs/e2e_log.json.

Start the app first (python3 -m eda_app.web), then:  python3 tests/screenshots.py
The script plays the roles of the prospect, the underwriter, the data steward and the
actuary, and drops new data into the lake between steps so that the asynchronous
pipeline changes what the next quote costs.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)
BASE = f"http://localhost:{os.environ.get('PORT', '5000')}"
LOG = {}


def tool(*args):
    out = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    print(out.strip())
    return out


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5)

        def shot(name, full=True):
            pg.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)
            print("shot", name)

        def new_quote(name, dob, tax, zip5, plan, cov, riders=(), channel="WEB", sitcode=""):
            pg.goto(f"{BASE}/quote/new")
            pg.fill("input[name=name]", name); pg.fill("input[name=dob]", dob); pg.fill("input[name=tax_id]", tax)
            pg.fill("input[name=line1]", "12 Main St"); pg.fill("input[name=city]", "Springfield")
            pg.fill("input[name=zip5]", zip5); pg.select_option("select[name=channel]", channel)
            pg.fill("input[name=sitcode]", sitcode); pg.select_option("select[name=plan]", plan)
            pg.fill("input[name=coverage]", str(cov))
            for r in riders:
                pg.check(f"input[name=riders][value={r}]")
            return pg

        def submit_quote():
            pg.click("text=Rate my quote")
            pg.wait_for_url(re.compile(r".*/quote/\d+$"))
            return int(pg.url.rsplit("/", 1)[1])

        def premium():
            return pg.locator("tr:has-text('Total monthly premium') td").last.inner_text()

        pg.goto(BASE); shot("01_dashboard_start")

        # ---- Case A: straight-through processing ----------------------------------------
        new_quote("Dana Rivera", "1988-03-14", "555-01-7788", "17875", "AH01", 50000)   # Harris County, TX
        shot("02_quote_form")
        qa = submit_quote(); LOG["A_quote"] = qa; LOG["A_premium_v1"] = premium()
        shot("03_quote_offered")
        pg.click("button[value=accept]")
        pg.click("text=Submit application")
        shot("04_quote_auto_approved")
        pg.click("a[href^='/policy/']"); LOG["A_policy"] = pg.url.rsplit("/", 1)[1]
        shot("05_policy_issued")

        # ---- Case B: referral to an underwriter ------------------------------------------
        new_quote("Keith Barnes", "1969-07-22", "555-02-4411", "10093", "AH02", 60000, riders=["AH02R1"],
                  channel="AGENT", sitcode="17")                                         # Greene County, AL
        qb = submit_quote(); LOG["B_quote"] = qb
        pg.click("button[value=accept]")
        pg.check("input[name=conditions][value=DIAB]")
        pg.click("text=Submit application")
        shot("06_quote_referred")
        pg.goto(f"{BASE}/underwriting"); shot("07_underwriting_queue", full=False)
        card = pg.locator(".card", has_text=f"quote {qb}").first
        card.locator("input[name=note]").fill("HbA1c report reviewed; accept at standard rate with rider")
        card.locator("button[value=approve]").click()
        shot("08_quote_after_underwriter")

        # ---- Data arrives: claim notes + new health-indicator release ---------------------
        tool("tools/simulate_notes.py", "--n", "3000", "--seed", "7")
        tool("tools/simulate_release.py", "--year", "2026", "--scenario", "mild")
        pg.goto(f"{BASE}/insights"); pg.click("text=Scan lake now"); pg.wait_for_load_state()
        shot("09_insights_after_mild_release")
        pg.click("table a[href^='/run/'] >> nth=0"); shot("10_run_detail_promoted")
        pg.goto(f"{BASE}/insights"); pg.click("table a[href^='/run/'] >> nth=1"); shot("11_run_detail_notes")

        # ---- Same customer quotes again: the price now uses the re-trained model ---------
        new_quote("Dana Rivera", "1988-03-14", "555-01-7788", "17875", "AH01", 50000)
        qa2 = submit_quote(); LOG["A2_quote"] = qa2; LOG["A_premium_v2"] = premium()
        shot("12_requote_after_retrain")

        # ---- A broken release is quarantined by the data-quality rules -------------------
        tool("tools/simulate_release.py", "--year", "2027", "--scenario", "corrupt")
        pg.goto(f"{BASE}/insights"); pg.click("text=Scan lake now"); pg.wait_for_load_state()
        pg.click("table a[href^='/run/'] >> nth=0"); shot("13_run_rejected_dq")

        # ---- A large regional shift is held for an actuary --------------------------------
        tool("tools/simulate_release.py", "--year", "2027", "--scenario", "shift")
        pg.goto(f"{BASE}/insights"); pg.click("text=Scan lake now"); pg.wait_for_load_state()
        shot("14_insights_held_for_actuary")
        pg.click("table a[href^='/run/'] >> nth=0"); shot("15_run_detail_held")
        pg.goto(f"{BASE}/insights"); pg.click("text=Approve & promote"); pg.wait_for_load_state()
        shot("16_insights_after_approval")
        new_quote("Dana Rivera", "1988-03-14", "555-01-7788", "17875", "AH01", 50000)
        qa3 = submit_quote(); LOG["A3_quote"] = qa3; LOG["A_premium_v3"] = premium()
        shot("17_requote_after_approval")

        pg.goto(BASE); shot("18_dashboard_end")
        b.close()

    # REST channel uses the same workflow code
    req = urllib.request.Request(f"{BASE}/api/quote", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"name": "Priya Nair", "dob": "1992-11-02", "tax_id": "555-03-9001",
                                                  "zip5": "15580", "lines": [{"product": "AH03", "coverage": 40000},
                                                                             {"product": "AH03R1", "coverage": 20000,
                                                                              "role": "SPOUSE"}]}).encode())
    LOG["api_response"] = json.loads(urllib.request.urlopen(req).read())
    (ROOT / "docs" / "e2e_log.json").write_text(json.dumps(LOG, indent=2))
    print(json.dumps(LOG, indent=2))


if __name__ == "__main__":
    main()
