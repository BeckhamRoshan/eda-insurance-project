"""Governance actions that need only the database (no ML libraries).

They are kept apart from pipeline.py so that the web application can run them in a
lightweight deployment (for example the hosted demo on Vercel), where the training
libraries are not installed.
"""
from datetime import date

from sqlalchemy import text

from eda_app.db import engine

M1_NAME, M2_NAME = "county_diabetes_prevalence", "county_high_chronic_burden"


def promote(conn, model_id, name, approver):
    conn.execute(text("UPDATE analytics.model_version SET champion = false, model_status = 'RETIRED' "
                      "WHERE model_name = :n AND champion"), {"n": name})
    conn.execute(text("UPDATE analytics.model_version SET champion = true, model_status = 'APPROVED', "
                      "approved_by = :a, approved_at = now(), promoted_at = now() WHERE model_version_id = :m"),
                 {"a": approver, "m": model_id})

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
