"""Data-driven program module: the hybrid data pipeline and seamless model re-training.

    python -m datadriven.pipeline bootstrap     # first champion models from the Part III data
    python -m datadriven.pipeline scan          # one scan of the lake (what the scheduler runs)
    python -m datadriven.pipeline approve <id>  # actuary approves a candidate held by the gate

Cycle for a new PLACES release (report Figure 4.3):
  detect file (SHA-256) -> register RAW version -> data-quality rules -> curate into
  analytics.geo_indicator -> refresh feature view -> re-train M1/M2/M3 (state-grouped CV)
  -> champion/challenger gate (performance, fairness, stability) -> write candidate scores
  -> promote automatically (or hold for actuarial approval) -> new approved territory
  factors become effective -> the OLTP quote process picks them up on the next quote.

The OLTP application never calls this module synchronously.  The two sides meet only
through governed tables (analytics.rating_factor, analytics.county_risk_score,
lake.document_tag), which is what keeps quoting fast and the pipeline replaceable.
"""
import json
import sys
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eda_app.db import engine  # noqa: E402

from . import lake, training  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
MODELS.mkdir(exist_ok=True)
PART3 = ROOT.parent / "part3"

M1_NAME, M2_NAME, M5_NAME = "county_diabetes_prevalence", "county_high_chronic_burden", "claim_note_condition_tagger"
A_H_PLANS = ["AH01", "AH02", "AH03"]
CREDIBILITY = 0.5                   # weight of public data in the factor (Part III 4.9)
FACTOR_BOUNDS = (0.85, 1.20)

# ---- governance policy AG-1 (report section 6.5) -------------------------------------
GATE = {
    "m1_min_r2": 0.80,              # absolute floor (Part III champion: 0.87)
    "m1_max_r2_drop": 0.02,         # candidate CV R2 may not be worse than champion out-of-time R2 - 0.02
    "m2_min_auc": 0.90,
    "fair_max_abs_err_pp": 0.75,    # mean diabetes error in every audit group within +/-0.75 pp
    "auto_max_factor_change": 0.05, # larger moves in any district need an actuary
}
NOTES_RETRAIN_MIN = 2000            # new labelled notes before M5 is re-trained


def utcnow():
    return datetime.now()


class RunLog:
    def __init__(self):
        self.lines = []

    def __call__(self, msg):
        line = f"{utcnow():%H:%M:%S} {msg}"
        self.lines.append(line)
        print(line, flush=True)

    def text(self):
        return "\n".join(self.lines)


def wf(conn, case_id, activity, to_state=None, model_version_id=None, **details):
    conn.execute(text("""INSERT INTO ods.workflow_event (case_type, case_id, activity, actor, to_state,
                         model_version_id, details) VALUES ('PIPELINE', :c, :a, 'datadriven.pipeline', :t, :m, :d)"""),
                 {"c": str(case_id), "a": activity, "t": to_state, "m": model_version_id,
                  "d": json.dumps(details, default=str) if details else None})


def start_run(trigger, detail):
    with engine.begin() as c:
        return c.execute(text("INSERT INTO analytics.pipeline_run (trigger_kind, trigger_detail) VALUES (:k, :d) "
                              "RETURNING run_id"), {"k": trigger, "d": detail}).scalar_one()


def finish_run(run_id, status, log: RunLog, **cols):
    sets = ", ".join(f"{k} = :{k}" for k in cols)
    params = {k: (json.dumps(v, default=str) if isinstance(v, dict) else v) for k, v in cols.items()}
    with engine.begin() as c:
        c.execute(text(f"UPDATE analytics.pipeline_run SET status = :s, finished_at = now(), log = :l"
                       f"{', ' + sets if sets else ''} WHERE run_id = :r"),
                  {"s": status, "l": log.text(), "r": run_id, **params})
        wf(c, run_id, "Pipeline run finished", status, cols.get("candidate_model_id"))


def champion(conn, name):
    return conn.execute(text("SELECT model_version_id, artifact_path, metrics, version_label FROM analytics.model_version "
                             "WHERE model_name = :n AND champion"), {"n": name}).first()


def next_label(conn, name):
    n = conn.execute(text("SELECT count(*) FROM analytics.model_version WHERE model_name = :n"), {"n": name}).scalar()
    return f"{n + 1}.0.0" if n else "1.0.0"


def register_model(conn, name, label, algorithm, metrics, artifact, trained_on, fairness):
    return conn.execute(text("""
        INSERT INTO analytics.model_version (model_name, trained_on_version_id, fairness_review_ref, version_label,
                                             algorithm, model_status, metrics, artifact_path)
        VALUES (:n, :v, :f, :l, :a, 'CANDIDATE', :m, :p) RETURNING model_version_id"""),
        {"n": name, "v": trained_on, "f": fairness, "l": label, "a": algorithm,
         "m": json.dumps(metrics, default=str), "p": str(artifact.relative_to(ROOT))}).scalar_one()


def promote(conn, model_id, name, approver):
    conn.execute(text("UPDATE analytics.model_version SET champion = false, model_status = 'RETIRED' "
                      "WHERE model_name = :n AND champion"), {"n": name})
    conn.execute(text("UPDATE analytics.model_version SET champion = true, model_status = 'APPROVED', "
                      "approved_by = :a, approved_at = now(), promoted_at = now() WHERE model_version_id = :m"),
                 {"a": approver, "m": model_id})


# ------------------------------------------------------------------ scoring write-back
def district_factors(conn, full: pd.DataFrame):
    ok = full["pred"].notna() & full["population"].notna()
    nat = np.average(full.loc[ok, "pred"], weights=full.loc[ok, "population"])
    tcm = pd.read_sql("SELECT tc.territory_id, tc.county_fips FROM ods.territory_county tc "
                      "JOIN ods.sales_territory t ON t.territory_id = tc.territory_id WHERE t.level = 'DISTRICT'", conn)
    tf = tcm.merge(full.loc[ok, ["county_fips", "pred", "population"]], on="county_fips")
    tf = tf.groupby("territory_id").apply(lambda g: np.average(g.pred, weights=g.population), include_groups=False)
    tf = tf.rename("pred").reset_index()
    tf["factor"] = (1 + CREDIBILITY * (tf.pred / nat - 1)).clip(*FACTOR_BOUNDS).round(4)
    return tf, float(nat)


def current_factors(conn):
    return pd.read_sql("SELECT territory_id, factor AS current FROM analytics.v_current_rating_factor "
                       "WHERE product_code = 'AH01'", conn)


def write_scores(conn, full, m1_id, m2_id, scored_at):
    conn.execute(text("DELETE FROM analytics.county_risk_score WHERE model_version_id IN (:a, :b)"), {"a": m1_id, "b": m2_id})
    nn = lambda v, nd=4: None if v is None or pd.isna(v) else round(float(v), nd)
    rows1 = [{"c": r.county_fips, "m": m1_id, "d": scored_at, "p": nn(r.pred), "a": nn(r.diabetes),
              "h": None, "z": nn(r.residual_z), "k": None if pd.isna(r.segment) else int(r.segment), "t": None}
             for r in full.itertuples()]
    rows2 = [{"c": r.county_fips, "m": m2_id, "d": scored_at, "p": None, "a": None, "h": nn(r.p_high),
              "z": None, "k": None, "t": None if pd.isna(r.p_high) else r.tier} for r in full.itertuples()]
    conn.execute(text("""INSERT INTO analytics.county_risk_score (county_fips, model_version_id, scored_at, predicted_value,
                         actual_value, high_risk_prob, residual_z, cluster_id, risk_tier)
                         VALUES (:c, :m, :d, :p, :a, :h, :z, :k, :t)"""), rows1 + rows2)


def write_factors(conn, tf, model_id, effective, approved, drivers):
    rows = [{"p": p, "t": int(r.territory_id), "e": effective, "m": model_id, "f": float(r.factor),
             "d": drivers, "a": approved} for r in tf.itertuples() for p in A_H_PLANS]
    conn.execute(text("""INSERT INTO analytics.rating_factor (product_code, territory_id, effective_date, model_version_id,
                                                              factor, driver_measures, approved)
                         VALUES (:p, :t, :e, :m, :f, :d, :a)
                         ON CONFLICT (product_code, territory_id, effective_date) DO UPDATE
                         SET model_version_id = EXCLUDED.model_version_id, factor = EXCLUDED.factor,
                             driver_measures = EXCLUDED.driver_measures, approved = EXCLUDED.approved"""), rows)
    return len(rows)


def write_account_profiles(conn, m2_id, m1_id, as_of):
    conn.execute(text("""
        INSERT INTO analytics.account_risk_profile (account_id, as_of_date, model_version_id, condition_code,
                                                    expected_prevalence, risk_index, risk_tier)
        SELECT a.account_id, :d, :m2, 'DIAB', round(s1.predicted_value / 100, 4), s2.high_risk_prob, s2.risk_tier
        FROM ods.account a
        JOIN ref.address ad ON ad.address_id = a.location_address_id
        JOIN analytics.county_risk_score s1 ON s1.county_fips = ad.county_fips AND s1.model_version_id = :m1
        JOIN analytics.county_risk_score s2 ON s2.county_fips = ad.county_fips AND s2.model_version_id = :m2
        WHERE s2.high_risk_prob IS NOT NULL AND s1.predicted_value IS NOT NULL
        ON CONFLICT DO NOTHING"""), {"d": as_of, "m1": m1_id, "m2": m2_id})


def refresh_read_models(conn):
    conn.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY analytics.mv_quote_funnel"))


# ------------------------------------------------------------------ fairness audit groups
def audit_groups(d: pd.DataFrame):
    """Groups used by the fairness gate.

    * urbanicity quartile (log population density) - always available;
    * minority-share quartile from the CONFIDENTIAL Census asset of Part III, when the
      cleaned file is present in the lake (it is used for auditing only, never as a feature).
    """
    groups = {"urbanicity_quartile": pd.qcut(d["log_density"], 4, labels=["Q1 rural", "Q2", "Q3", "Q4 urban"])}
    for p in [ROOT / "lake" / "cleaned" / "census_race_audit.parquet",
              PART3 / "datalake" / "lake" / "cleaned" / "census_race_audit.parquet"]:
        if p.exists():
            aud = pd.read_parquet(p)
            m = d[["county_fips"]].merge(aud, on="county_fips", how="left")
            groups["minority_quartile"] = pd.qcut(m["minority_pct"], 4, labels=["Q1", "Q2", "Q3", "Q4"])
            break
    return groups


# ------------------------------------------------------------------ the M1/M2 cycle
def retrain_and_gate(trained_on_version, run_id, log: RunLog, bootstrap=False, effective=None):
    with engine.connect() as conn:
        df = training.load_frame(conn)
        ch1, ch2 = champion(conn, M1_NAME), champion(conn, M2_NAME)
        cur = current_factors(conn)
    d = training.modelling_rows(df)
    log(f"modelling frame: {len(d)} counties, {d.state_fips.nunique()} states")

    m1, m1_alg, m1_scores, m1_oof, resid_z = training.train_m1(d)
    m2, m2_alg, m2_scores, m2_oof, y2, thr = training.train_m2(d)
    seg = training.train_m3(d)
    log(f"M1 candidates {m1_scores} -> {m1_alg}")
    log(f"M2 candidates {m2_scores} -> {m2_alg}")

    gate = {"policy": GATE, "checks": {}}
    X = d[training.FEATURES].values
    # champion out-of-time performance on the NEW data
    if ch1 and not bootstrap:
        old1 = joblib.load(ROOT / ch1.artifact_path)
        champ_r2 = round(float(training.r2_score(d["diabetes"].values, old1.predict(X))), 4)
        cand_r2 = m1_scores[m1_alg]["R2"]
        gate["checks"]["m1_performance"] = {"candidate_cv_r2": cand_r2, "champion_oot_r2": champ_r2,
                                            "pass": cand_r2 >= GATE["m1_min_r2"] and cand_r2 >= champ_r2 - GATE["m1_max_r2_drop"]}
    else:
        gate["checks"]["m1_performance"] = {"candidate_cv_r2": m1_scores[m1_alg]["R2"],
                                            "pass": m1_scores[m1_alg]["R2"] >= GATE["m1_min_r2"]}
    if ch2 and not bootstrap:
        old2 = joblib.load(ROOT / ch2.artifact_path)
        champ_auc = round(float(training.roc_auc_score(y2, old2.predict_proba(X)[:, 1])), 4)
        gate["checks"]["m2_performance"] = {"candidate_cv_auc": m2_scores[m2_alg]["ROC_AUC"], "champion_oot_auc": champ_auc,
                                            "pass": m2_scores[m2_alg]["ROC_AUC"] >= GATE["m2_min_auc"]}
    else:
        gate["checks"]["m2_performance"] = {"candidate_cv_auc": m2_scores[m2_alg]["ROC_AUC"],
                                            "pass": m2_scores[m2_alg]["ROC_AUC"] >= GATE["m2_min_auc"]}
    fair = {name: training.calibration_by_group(d, m1_oof, g) for name, g in audit_groups(d).items()}
    worst = max(abs(v) for grp in fair.values() for v in grp.values())
    gate["checks"]["fairness"] = {"mean_error_pp_by_group": fair, "worst_abs_pp": round(worst, 3),
                                  "pass": worst <= GATE["fair_max_abs_err_pp"]}

    # score every county (also those not in the modelling frame get NULLs)
    full = df.copy()
    ok = full[training.FEATURES].notna().all(axis=1)
    full.loc[ok, "pred"] = m1.predict(full.loc[ok, training.FEATURES].values)
    full.loc[ok, "p_high"] = m2.predict_proba(full.loc[ok, training.FEATURES].values)[:, 1]
    full = full.merge(pd.DataFrame({"county_fips": d.county_fips, "residual_z": resid_z, "segment": seg}),
                      on="county_fips", how="left")
    full["tier"] = np.where(full.p_high >= 0.6, "HIGH", np.where(full.p_high >= 0.25, "MEDIUM", "LOW"))

    with engine.connect() as conn:
        tf, nat = district_factors(conn, full)
    cmp = tf.merge(cur, on="territory_id", how="left")
    cmp["change"] = (cmp.factor / cmp.current.astype(float) - 1).abs()
    max_change = 0.0 if cmp.current.isna().all() else round(float(cmp.change.max()), 4)
    gate["checks"]["stability"] = {"max_district_factor_change": max_change,
                                   "districts_over_limit": int((cmp.change > GATE["auto_max_factor_change"]).sum()),
                                   "auto_promotable": bool(bootstrap or max_change <= GATE["auto_max_factor_change"])}
    hard_pass = all(gate["checks"][k]["pass"] for k in ("m1_performance", "m2_performance", "fairness"))
    gate["decision"] = ("PROMOTE" if hard_pass and gate["checks"]["stability"]["auto_promotable"]
                        else "HOLD_FOR_ACTUARY" if hard_pass else "REJECT")
    log(f"gate: {json.dumps({k: v.get('pass', v.get('auto_promotable')) for k, v in gate['checks'].items()})} -> {gate['decision']}")

    with engine.begin() as conn:
        l1, l2 = next_label(conn, M1_NAME), next_label(conn, M2_NAME)
        p1, p2 = MODELS / f"m1_v{l1}.joblib", MODELS / f"m2_v{l2}.joblib"
        joblib.dump(m1, p1)
        joblib.dump(m2, p2)
        fair_ref = f"pipeline_run {run_id}: worst group mean error {gate['checks']['fairness']['worst_abs_pp']} pp"
        m1_id = register_model(conn, M1_NAME, l1, m1_alg, {"cv": m1_scores, "gate": gate}, p1, trained_on_version, fair_ref)
        m2_id = register_model(conn, M2_NAME, l2, m2_alg, {"cv": m2_scores, "threshold": thr}, p2, trained_on_version,
                               "M2 is triage-only (Part III 4.8); not used in price")
        write_scores(conn, full, m1_id, m2_id, date.today())
        drivers = "M1 predicted diabetes from CHECKUP, ACCESS2, LPA, CSMOKING, BINGE, UNEMP_RATE, POP_DENSITY, ADULT_SHARE, SLEEP"
        if gate["decision"] == "PROMOTE":
            eff = effective or date.today()
            n = write_factors(conn, tf, m1_id, eff, True, drivers)
            approver = "bf2568 (actuarial sign-off of Part III review)" if bootstrap else "auto-gate (policy AG-1)"
            promote(conn, m1_id, M1_NAME, approver)
            promote(conn, m2_id, M2_NAME, approver)
            write_account_profiles(conn, m2_id, m1_id, date.today())
            wf(conn, run_id, "Model promoted", "CHAMPION", m1_id, factors=n, effective=str(eff), approver=approver)
            log(f"promoted M1 v{l1} (id {m1_id}) and M2 v{l2} (id {m2_id}); {n} approved factors effective {eff}")
        elif gate["decision"] == "HOLD_FOR_ACTUARY":
            first_next_month = (date.today().replace(day=1) + pd.offsets.MonthBegin(1)).date()
            n = write_factors(conn, tf, m1_id, first_next_month, False, drivers)
            wf(conn, run_id, "Candidate held for actuarial approval", "CANDIDATE", m1_id,
               max_change=max_change, proposed_effective=str(first_next_month))
            log(f"candidate M1 v{l1} held for approval: max district factor change {max_change:.1%}")
        else:
            conn.execute(text("UPDATE analytics.model_version SET model_status = 'RETIRED' WHERE model_version_id IN (:a, :b)"),
                         {"a": m1_id, "b": m2_id})
            wf(conn, run_id, "Candidate rejected by gate", "REJECTED", m1_id)
            log("candidate rejected; champion unchanged")
        refresh_read_models(conn)
    return m1_id, (ch1.model_version_id if ch1 else None), gate


def process_places(log: RunLog, trigger="FILE_ARRIVAL"):
    with engine.connect() as conn:
        files = lake.pending_files(conn, "cdc_places", lake.ASSET_PLACES_RAW)
    if not files:
        return None
    path, digest = files[-1]                      # newest release wins; older pending ones are registered too
    run_id = start_run(trigger, f"new file {path.relative_to(lake.LAKE)}")
    log(f"run {run_id}: detected {path.relative_to(lake.LAKE)} (sha256 {digest[:12]}...)")
    try:
        df = lake.read_places(path)
        year = int(df["Year"].iloc[0]) if "Year" in df.columns else date.today().year
        with engine.begin() as conn:
            for p, h in files[:-1]:
                lake.register_version(conn, lake.ASSET_PLACES_RAW, p, h, None)
            raw_v = lake.register_version(conn, lake.ASSET_PLACES_RAW, path, digest, len(df),
                                          date(year, 1, 1), date(year, 12, 31))
            dq = lake.dq_places(conn, df)
            lake.record_dq(conn, raw_v, dq)
        failed = [n for n, ok, _ in dq if not ok]
        log(f"raw version {raw_v}; data-quality rules: {len(dq) - len(failed)}/{len(dq)} passed")
        if failed:
            log(f"REJECTED at data-quality stage: {failed}; release quarantined, models unchanged")
            finish_run(run_id, "REJECTED", log, new_version_id=raw_v,
                       gate_result={"stage": "data_quality", "failed_rules": failed})
            return run_id
        with engine.begin() as conn:
            cur_v, n = lake.curate_places(conn, df, raw_v, year)
        log(f"curated version {cur_v}: {n} indicator rows loaded; feature view refreshed")
        cand, champ, gate = retrain_and_gate(cur_v, run_id, log)
        status = {"PROMOTE": "SUCCEEDED", "HOLD_FOR_ACTUARY": "SUCCEEDED", "REJECT": "REJECTED"}[gate["decision"]]
        finish_run(run_id, status, log, new_version_id=cur_v, candidate_model_id=cand, champion_model_id=champ,
                   gate_result=gate)
    except Exception:
        log(traceback.format_exc())
        finish_run(run_id, "FAILED", log)
    return run_id


# ------------------------------------------------------------------ claim notes cycle (M5)
CAT2COND = {"E11": "DIAB", "E10": "DIAB", "I10": "CVD", "I25": "CVD", "I63": "CVD", "C50": "TUMOR", "C34": "TUMOR",
            "E78": "HLIP", "E66": "OBES", "J44": "CRD", "J45": "CRD"}


def labelled_notes(conn, df):
    lab = pd.read_sql(text("""SELECT claim_number, string_agg(icd10_category, ',') cats FROM ods.claim_diagnosis
                              WHERE claim_number = ANY(:c) GROUP BY 1"""), conn,
                      params={"c": list(df.claim_number.unique())})
    out = df.merge(lab, on="claim_number", how="inner")
    out["conds"] = out.cats.map(lambda s: sorted({CAT2COND[c] for c in s.split(",") if c in CAT2COND}))
    return out


def process_notes(log: RunLog, trigger="FILE_ARRIVAL"):
    with engine.connect() as conn:
        files = lake.pending_files(conn, "claim_notes", lake.ASSET_NOTES_RAW)
    if not files:
        return None
    run_id = start_run(trigger, f"{len(files)} new claim-note file(s)")
    try:
        with engine.connect() as conn:
            ch = champion(conn, M5_NAME)
        vec, clf, mlb = joblib.load(ROOT / ch.artifact_path)
        total = 0
        for path, digest in files:
            df = lake.read_notes(path)
            with engine.begin() as conn:
                v = lake.register_version(conn, lake.ASSET_NOTES_RAW, path, digest, len(df))
                dq = lake.dq_notes(df)
                lake.record_dq(conn, v, dq)
                if not all(ok for _, ok, _ in dq):
                    log(f"{path.name}: data-quality failure {[(n, m) for n, ok, m in dq if not ok]}; quarantined")
                    continue
                docs = conn.execute(text("""
                    INSERT INTO lake.document (asset_id, created_at, retain_until, document_type, sha256, classification,
                                               mime_type, language, storage_path)
                    SELECT 131, now(), (n.claim_date::date + 3650), 'CLAIM_NOTE', md5(n.note_text) || md5(n.claim_number),
                           'PHI', 'text/plain', 'en', :p || '#' || n.claim_number
                    FROM jsonb_to_recordset(CAST(:j AS jsonb)) AS n(claim_number text, claim_date text, note_text text)
                    ON CONFLICT (storage_path) DO NOTHING
                    RETURNING document_id, split_part(storage_path, '#', 2) AS claim_number"""),
                    {"p": "lake://" + str(path.relative_to(lake.LAKE)),
                     "j": df[["claim_number", "claim_date", "note_text"]].astype(str).to_json(orient="records")}).all()
                ids = pd.DataFrame(docs, columns=["document_id", "claim_number"])
                conn.execute(text("""INSERT INTO lake.claim_document (claim_date, document_id, claim_number)
                                     SELECT c.claim_date, x.document_id, c.claim_number
                                     FROM jsonb_to_recordset(CAST(:j AS jsonb)) AS x(document_id bigint, claim_number text)
                                     JOIN ods.claim c ON c.claim_number = x.claim_number
                                     ON CONFLICT DO NOTHING"""), {"j": ids.to_json(orient="records")})
                m = df.merge(ids, on="claim_number")
                P = clf.predict_proba(vec.transform(m.note_text))
                tags = [{"d": int(r), "m": ch.model_version_id, "v": mlb.classes_[j], "c": round(float(P[i, j]), 3)}
                        for i, r in enumerate(m.document_id) for j in range(P.shape[1]) if P[i, j] >= 0.5]
                if tags:
                    conn.execute(text("""INSERT INTO lake.document_tag (document_id, model_version_id, confidence, tag_type, tag_value)
                                         VALUES (:d, :m, :c, 'CONDITION', :v) ON CONFLICT DO NOTHING"""), tags)
                total += len(m)
                log(f"{path.name}: {len(m)} notes stored as PHI documents, {len(tags)} condition tags by M5 v{ch.version_label}")
        # seamless re-training once enough new labelled notes have arrived
        all_files = sorted((lake.LAKE / "raw" / "claim_notes").glob("ingest_date=*/*.jsonl"))
        notes = pd.concat([lake.read_notes(p) for p in all_files], ignore_index=True)
        with engine.connect() as conn:
            notes = labelled_notes(conn, notes)
        trained_n = (ch.metrics or {}).get("trained_notes", 0)
        gate = {"labelled_notes": len(notes), "trained_notes": trained_n, "min_new": NOTES_RETRAIN_MIN}
        if len(notes) - trained_n >= NOTES_RETRAIN_MIN:
            bundle, cand_f1, (tr, te, Y) = training.train_m5(notes)
            champ_f1 = training.m5_score((vec, clf, mlb), notes, te, Y)
            gate.update(candidate_micro_f1=cand_f1, champion_micro_f1=champ_f1,
                        decision="PROMOTE" if cand_f1 >= champ_f1 - 0.005 else "REJECT")
            log(f"M5 re-train on {len(notes)} notes: candidate micro-F1 {cand_f1} vs champion {champ_f1} -> {gate['decision']}")
            with engine.begin() as conn:
                lab = next_label(conn, M5_NAME)
                p = MODELS / f"m5_v{lab}.joblib"
                joblib.dump(bundle, p)
                mid = register_model(conn, M5_NAME, lab, "TF-IDF 1-3gram + one-vs-rest logistic regression",
                                     {"micro_f1": cand_f1, "trained_notes": len(notes), "gate": gate}, p, None,
                                     "notes are PHI; outputs stay in lake.document_tag")
                if gate["decision"] == "PROMOTE":
                    promote(conn, mid, M5_NAME, "auto-gate (policy AG-1)")
                    wf(conn, run_id, "Model promoted", "CHAMPION", mid, model=M5_NAME)
                else:
                    conn.execute(text("UPDATE analytics.model_version SET model_status = 'RETIRED' "
                                      "WHERE model_version_id = :m"), {"m": mid})
                    wf(conn, run_id, "Candidate rejected by gate", "REJECTED", mid, model=M5_NAME)
            finish_run(run_id, "SUCCEEDED", log, candidate_model_id=mid, champion_model_id=ch.model_version_id,
                       gate_result=gate)
        else:
            log(f"M5 not re-trained: {len(notes) - trained_n} new labelled notes < {NOTES_RETRAIN_MIN}")
            finish_run(run_id, "SUCCEEDED", log, gate_result=gate)
    except Exception:
        log(traceback.format_exc())
        finish_run(run_id, "FAILED", log)
    return run_id


def scan(trigger="FILE_ARRIVAL"):
    """One pass over the lake.  Returns the run ids that were created."""
    log = RunLog()
    runs = [r for r in (process_places(log, trigger), process_notes(RunLog(), trigger)) if r]
    if not runs:
        print(f"{utcnow():%H:%M:%S} no new data in the lake", flush=True)
    return runs


# ------------------------------------------------------------------ bootstrap & approval
def bootstrap():
    """First champions, trained on the Part III data (PLACES 2025 release, version 103)."""
    log = RunLog()
    run_id = start_run("MANUAL", "bootstrap from Part III curated data (dataset_version 103)")
    m1, _, gate = retrain_and_gate(103, run_id, log, bootstrap=True, effective=date(2026, 1, 1))
    finish_run(run_id, "SUCCEEDED", log, new_version_id=103, candidate_model_id=m1, gate_result=gate)
    # M5: the Part III claim-note tagger becomes the first champion
    with engine.begin() as conn:
        src = PART3 / "ml" / "models" / "m5_note_tagger.joblib"
        dst = MODELS / "m5_v1.0.0.joblib"
        dst.write_bytes(src.read_bytes())
        summ = json.loads((PART3 / "ml" / "outputs" / "summary.json").read_text()) \
            if (PART3 / "ml" / "outputs" / "summary.json").exists() else {}
        mid = register_model(conn, M5_NAME, "1.0.0", "TF-IDF 1-3gram + one-vs-rest logistic regression",
                             {"micro_f1": 0.943, "trained_notes": 0, "source": "Part III (Table 14)", **summ.get("M5", {})},
                             dst, None, "notes are PHI; outputs stay in lake.document_tag")
        promote(conn, mid, M5_NAME, "bf2568 (Part III review)")
    # the Part III training corpus (notes of the 49,788 claim-note documents already in lake.document)
    # is re-created in the RAW zone and registered, so that later re-training uses old + new notes
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "tools" / "simulate_notes.py"), "--part3-corpus"], check=True)
    corpus = sorted((lake.LAKE / "raw" / "claim_notes" / "ingest_date=2026-12-03").glob("*.jsonl"))[0]
    with engine.begin() as conn:
        n = sum(1 for _ in open(corpus))
        lake.register_version(conn, lake.ASSET_NOTES_RAW, corpus, lake.sha256(corpus), n)
        conn.execute(text("UPDATE analytics.model_version SET metrics = metrics || jsonb_build_object('trained_notes', CAST(:n AS int)) "
                          "WHERE model_version_id = :m"), {"n": n, "m": mid})
    print("bootstrap complete")


def approve(model_version_id: int, approver: str):
    """Actuary approves a candidate that the gate held (factor move > 5%)."""
    with engine.begin() as conn:
        mv = conn.execute(text("SELECT model_name, model_status FROM analytics.model_version WHERE model_version_id = :m"),
                          {"m": model_version_id}).first()
        if not mv or mv.model_name != M1_NAME or mv.model_status != "CANDIDATE":
            raise ValueError("only a CANDIDATE M1 model can be approved")
        conn.execute(text("""DELETE FROM analytics.rating_factor rf USING analytics.rating_factor c
                             WHERE c.model_version_id = :m AND rf.product_code = c.product_code
                               AND rf.territory_id = c.territory_id AND rf.effective_date = current_date
                               AND rf.model_version_id <> :m"""), {"m": model_version_id})
        conn.execute(text("UPDATE analytics.rating_factor SET approved = true, effective_date = current_date "
                          "WHERE model_version_id = :m"), {"m": model_version_id})
        m2 = conn.execute(text("""SELECT model_version_id FROM analytics.model_version WHERE model_name = :n
                                  AND model_status = 'CANDIDATE' ORDER BY model_version_id DESC LIMIT 1"""),
                          {"n": M2_NAME}).scalar()
        promote(conn, model_version_id, M1_NAME, approver)
        if m2:
            promote(conn, m2, M2_NAME, approver)
            write_account_profiles(conn, m2, model_version_id, date.today())
        conn.execute(text("""INSERT INTO ods.workflow_event (case_type, case_id, activity, actor, to_state, model_version_id)
                             VALUES ('MODEL', :m, 'Actuarial approval of candidate', :a, 'CHAMPION', :m)"""),
                     {"m": model_version_id, "a": approver})
        refresh_read_models(conn)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scan"
    if cmd == "bootstrap":
        bootstrap()
    elif cmd == "scan":
        scan("MANUAL" if "--manual" in sys.argv else "FILE_ARRIVAL")
    elif cmd == "approve":
        approve(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "actuary")
    else:
        print(__doc__)
