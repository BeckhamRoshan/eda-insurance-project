"""Drop a batch of new claim notes (JSON lines, PHI) into the RAW zone of the lake.

Real claim notes cannot be used in a course project (Part III 4.7), so notes are generated
for real claims in the ODS with the Part III generator (shared phrases, negations, missing
and extra mentions).  Each line: {"claim_number", "claim_date", "note_text"}.

    python tools/simulate_notes.py --n 3000
"""
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eda_app.db import engine  # noqa: E402
from datadriven.lake import LAKE  # noqa: E402

VOC = {
 "DIAB": ["elevated hba1c", "type 2 diabetes", "metformin refill", "insulin adjustment", "diabetic foot ulcer",
          "glucose elevated", "dm follow-up", "retinopathy screening", "neuropathy in feet", "endocrinology referral"],
 "CVD": ["chest pain", "hypertension uncontrolled", "stent placement", "ecg abnormal", "angina", "elevated blood pressure",
         "cardiology referral", "atrial fibrillation", "stroke symptoms", "shortness of breath on exertion"],
 "TUMOR": ["biopsy", "oncology referral", "chemotherapy cycle", "mass on imaging", "carcinoma", "radiation therapy",
           "markers elevated", "follow-up imaging", "lesion noted"],
 "HLIP": ["ldl elevated", "statin started", "hyperlipidemia", "cholesterol elevated", "triglycerides high",
          "lipid panel abnormal", "statin refill"],
 "OBES": ["bmi 41", "bariatric referral", "obesity", "weight management program", "bmi over 35", "weight gain"],
 "CRD": ["copd exacerbation", "inhaler refill", "spirometry reduced", "nebulizer", "asthma", "shortness of breath",
         "oxygen saturation low", "pulmonology referral"],
 "NONE": ["fracture of forearm", "laceration repaired", "sprained ankle", "appendectomy", "upper respiratory infection",
          "back pain", "fall at home", "dental injury", "x-ray negative", "chest wall bruise", "follow-up imaging"],
}
FILL = ["patient seen in clinic", "member called re claim", "documents received", "provider notes reviewed",
        "follow up in 2 weeks", "claim submitted by provider", "prior auth checked", "eligibility verified",
        "itemized bill attached", "no further action", "referral received", "labs ordered"]
NEG = {"DIAB": ["no history of diabetes", "glucose normal", "ruled out diabetes"],
       "CVD": ["denies chest pain", "blood pressure normal", "ecg normal"],
       "TUMOR": ["biopsy negative", "no mass", "ruled out carcinoma"],
       "HLIP": ["lipids normal", "cholesterol normal"], "OBES": ["bmi normal", "weight stable"],
       "CRD": ["lungs clear", "no shortness of breath"]}
CAT2COND = {"E11": "DIAB", "E10": "DIAB", "I10": "CVD", "I25": "CVD", "I63": "CVD", "C50": "TUMOR", "C34": "TUMOR",
            "E78": "HLIP", "E66": "OBES", "J44": "CRD", "J45": "CRD"}
ALLC = ["CVD", "DIAB", "TUMOR", "HLIP", "OBES", "CRD"]


def make_note(rng, conds):
    parts = list(rng.choice(FILL, size=rng.integers(2, 5), replace=False))
    for c in conds:
        if rng.random() < 0.08:
            continue
        parts += list(rng.choice(VOC[c], size=rng.integers(1, 3), replace=False))
    for _ in range(rng.integers(0, 3)):
        if rng.random() < 0.4:
            parts.append(rng.choice(NEG[rng.choice([k for k in ALLC if k not in conds])]))
    if rng.random() < 0.10:
        parts.append("history of " + rng.choice(VOC[rng.choice([k for k in ALLC if k not in conds])]))
    if not conds or rng.random() < 0.3:
        parts += list(rng.choice(VOC["NONE"], size=rng.integers(1, 3), replace=False))
    rng.shuffle(parts)
    return "; ".join(parts) + "."


def part3_corpus():
    rng = np.random.default_rng(2433)
    claims = pd.read_sql("""
        SELECT cd.claim_number, cd.claim_date, string_agg(d.icd10_category, ',' ORDER BY d.diagnosis_seq) cats
        FROM lake.claim_document cd
        JOIN ods.claim_diagnosis d ON d.claim_number = cd.claim_number AND d.claim_date = cd.claim_date
        GROUP BY 1, 2 ORDER BY 1""", engine)
    folder = LAKE / "raw" / "claim_notes" / "ingest_date=2026-12-03"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "claim_notes_part3_corpus.jsonl"
    write(path, claims, rng)


def write(path, claims, rng):
    with open(path, "w") as f:
        for r in claims.itertuples():
            conds = sorted({CAT2COND[c] for c in r.cats.split(",") if c in CAT2COND})
            f.write(json.dumps({"claim_number": r.claim_number, "claim_date": str(r.claim_date),
                                "note_text": make_note(rng, conds)}) + "\n")
    print(f"wrote {path.relative_to(ROOT)} ({len(claims)} notes)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--part3-corpus", action="store_true",
                    help="re-create the Part III corpus for the claim-note documents already in lake.document")
    a = ap.parse_args()
    if a.part3_corpus:
        return part3_corpus()
    seed = a.seed if a.seed is not None else int(datetime.now().timestamp())
    rng = np.random.default_rng(seed)
    claims = pd.read_sql(f"""
        SELECT c.claim_number, c.claim_date, string_agg(d.icd10_category, ',') cats
        FROM ods.claim c JOIN ods.claim_diagnosis d ON d.claim_number = c.claim_number AND d.claim_date = c.claim_date
        WHERE c.claim_date >= DATE '2026-06-01'
          AND NOT EXISTS (SELECT 1 FROM lake.claim_document cd WHERE cd.claim_number = c.claim_number)
        GROUP BY 1, 2 ORDER BY random() LIMIT {int(a.n)}""", engine)
    folder = LAKE / "raw" / "claim_notes" / f"ingest_date={date.today():%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"claim_notes_{datetime.now():%H%M%S}.jsonl"
    write(path, claims, rng)


if __name__ == "__main__":
    main()
