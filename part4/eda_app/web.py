"""Web front end of the end-to-end solution (Flask + SQLAlchemy ORM).

    python -m eda_app.web            # http://localhost:5000
    EDA_SCHEDULER=1 python -m eda_app.web   # also starts the lake watcher in a background thread

Pages map to the actors of the use-case model:
  /quote/new            prospect / agent / employer channel  (UC-1..UC-4)
  /quote/<id>           offer, acceptance, application        (UC-4, UC-5) + case timeline
  /underwriting         underwriter work queue                (UC-6a)
  /policy/<no>          issued contract and its document      (UC-7..UC-9)
  /insights             actuary / data steward: models, gate, pipeline runs, factors
  /api/quote            JSON endpoint for partner channels (same workflow code)
"""
import os
from datetime import date, datetime
from decimal import Decimal

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func, select, text
from sqlalchemy.orm import joinedload, selectinload

from .db import HOSTED, SessionLocal, engine, session_scope
from .models import (Application, Contract, ContractDocument, County, ModelVersion, PipelineRun, Product, Quote,
                     UwRule, WorkflowEvent, ZipCounty)
from . import workflow as wfl

app = Flask(__name__)
app.secret_key = os.environ.get("EDA_SECRET", "dev-only-secret")


@app.context_processor
def inject_hosted():
    return {"hosted": HOSTED}


@app.template_filter("money")
def money(v):
    return "" if v is None else f"${Decimal(v):,.2f}"


@app.template_filter("ts")
def ts(v):
    return "" if v is None else v.strftime("%Y-%m-%d %H:%M:%S")


def counties_for_picker(s):
    rows = s.execute(text("""SELECT DISTINCT ON (c.county_fips) c.county_name || ', ' || st.state_code AS label, zc.zip5
                             FROM ref.county c JOIN ref.state st USING (state_fips)
                             JOIN ref.zip_county zc ON zc.county_fips = c.county_fips
                             ORDER BY c.county_fips, zc.zip5""")).all()
    return sorted(rows, key=lambda r: r.label)


# ------------------------------------------------------------------ dashboard
@app.route("/")
def dashboard():
    with SessionLocal() as s:
        k = s.execute(text("""
            SELECT (SELECT count(*) FROM ods.quote WHERE requested_at >= current_date)                  AS quotes_today,
                   (SELECT count(*) FROM ods.application WHERE uw_decision = 'REFER')                     AS referrals,
                   (SELECT count(*) FROM ods.contract WHERE issue_date = current_date)                    AS issued_today,
                   (SELECT count(*) FROM ods.contract WHERE status = 'INFORCE')                           AS inforce,
                   (SELECT count(*) FROM analytics.pipeline_run)                                          AS runs""")).one()
        champs = s.scalars(select(ModelVersion).where(ModelVersion.champion).order_by(ModelVersion.model_name)).all()
        last_run = s.scalars(select(PipelineRun).order_by(PipelineRun.run_id.desc()).limit(1)).first()
        funnel = s.execute(text("""SELECT coalesce(risk_tier, 'not scored') tier, sum(quotes) quotes, sum(accepted) accepted,
                                          round(sum(avg_monthly_prem * quotes) / sum(quotes), 2) avg_prem
                                   FROM analytics.mv_quote_funnel GROUP BY 1 ORDER BY 1""")).all()
        recent = s.scalars(select(WorkflowEvent).order_by(WorkflowEvent.event_id.desc()).limit(12)).all()
        return render_template("dashboard.html", k=k, champs=champs, last_run=last_run, funnel=funnel, recent=recent)


# ------------------------------------------------------------------ UC-1..UC-4
@app.route("/quote/new", methods=["GET", "POST"])
def quote_new():
    with SessionLocal() as s:
        plans = s.scalars(select(Product).where(Product.product_type == "PLAN").order_by(Product.product_code)).all()
        riders = s.scalars(select(Product).where(Product.product_type == "RIDER").order_by(Product.product_code)).all()
        picker = counties_for_picker(s)
    if request.method == "GET":
        return render_template("quote_new.html", plans=plans, riders=riders, picker=picker, f={})
    f = request.form
    try:
        lines = [wfl.LineRequest(f["plan"], Decimal(f["coverage"]))]
        for r in f.getlist("riders"):
            lines.append(wfl.LineRequest(r, Decimal(f.get(f"cov_{r}") or f["coverage"]) / 2,
                                         "SPOUSE" if r == "AH03R1" else "INSURED"))
        with session_scope() as s:
            q = wfl.request_quote(s, name=f["name"], dob=date.fromisoformat(f["dob"]), tax_id=f["tax_id"],
                                  zip5=f["zip5"].strip(), line1=f["line1"], city=f["city"], lines=lines,
                                  channel=f.get("channel", "WEB"),
                                  sitcode_id=int(f["sitcode"]) if f.get("sitcode") else None,
                                  actor=f"{f.get('channel', 'WEB').lower()}-channel")
            qid = q.quote_id
        return redirect(url_for("quote_view", quote_id=qid))
    except (wfl.WorkflowError, ValueError, KeyError) as e:
        flash(str(e), "error")
        return render_template("quote_new.html", plans=plans, riders=riders, picker=picker, f=f), 400


@app.route("/quote/<int:quote_id>")
def quote_view(quote_id):
    with SessionLocal() as s:
        try:
            q = wfl.get_quote(s, quote_id)
        except wfl.WorkflowError:
            abort(404)
        q.prospect, q.county  # load while the session is open
        risk = wfl.county_risk(s, q.county_fips)
        mv = s.get(ModelVersion, q.model_version_id) if q.model_version_id else None
        events = case_events(s, q)
        app_ = q.application
        return render_template("quote.html", q=q, risk=risk, mv=mv, events=events, app_=app_)


def case_events(s, q):
    ids = [("QUOTE", str(q.quote_id))]
    if q.application:
        ids.append(("APPLICATION", str(q.application.application_id)))
        if q.application.contract_number:
            ids.append(("CONTRACT", q.application.contract_number))
    cond = " OR ".join(f"(case_type = '{t}' AND case_id = :c{i})" for i, (t, _) in enumerate(ids))
    return s.scalars(select(WorkflowEvent).where(text(cond)).order_by(WorkflowEvent.event_id),
                     {f"c{i}": c for i, (_, c) in enumerate(ids)}).all()


@app.post("/quote/<int:quote_id>/respond")
def quote_respond(quote_id):
    try:
        with session_scope() as s:
            wfl.respond_to_offer(s, wfl.get_quote(s, quote_id), request.form["answer"] == "accept")
    except wfl.WorkflowError as e:
        flash(str(e), "error")
    return redirect(url_for("quote_view", quote_id=quote_id))


@app.post("/quote/<int:quote_id>/apply")
def quote_apply(quote_id):
    try:
        with session_scope() as s:
            a = wfl.submit_application(s, wfl.get_quote(s, quote_id), request.form.getlist("conditions"),
                                       request.form.get("tobacco") == "yes")
            flash(f"Application {a.application_id}: {a.uw_decision}", "ok")
    except wfl.WorkflowError as e:
        flash(str(e), "error")
    return redirect(url_for("quote_view", quote_id=quote_id))


# ------------------------------------------------------------------ UC-6a
@app.route("/underwriting")
def underwriting():
    with SessionLocal() as s:
        # eager loading: 1 query for applications + 1 for quotes + 1 for lines (no N+1), see report 5.4
        apps = s.scalars(select(Application).where(Application.uw_decision == "REFER")
                         .options(joinedload(Application.quote).joinedload(Quote.prospect),
                                  joinedload(Application.quote).joinedload(Quote.county),
                                  joinedload(Application.quote).selectinload(Quote.lines))
                         .order_by(Application.submitted_at.desc()).limit(25)).unique().all()
        total = s.scalar(select(func.count()).select_from(Application).where(Application.uw_decision == "REFER"))
        rules = {r.rule_code: r for r in s.scalars(select(UwRule))}
        risks = {a.application_id: wfl.county_risk(s, a.quote.county_fips) for a in apps}
        return render_template("underwriting.html", apps=apps, rules=rules, risks=risks, total=total)


@app.post("/underwriting/<int:application_id>")
def underwriting_decide(application_id):
    try:
        with session_scope() as s:
            a = s.get(Application, application_id)
            wfl.underwriter_decision(s, a, request.form["decision"] == "approve",
                                     request.form.get("underwriter", "underwriter"), request.form.get("note", ""))
            qid = a.quote_id
        flash(f"Application {application_id} decided", "ok")
        return redirect(url_for("quote_view", quote_id=qid))
    except wfl.WorkflowError as e:
        flash(str(e), "error")
        return redirect(url_for("underwriting"))


# ------------------------------------------------------------------ UC-7..UC-9
@app.route("/policy/<contract_number>")
def policy(contract_number):
    with SessionLocal() as s:
        c = s.scalars(select(Contract).where(Contract.contract_number == contract_number)
                      .options(selectinload(Contract.benefits), selectinload(Contract.roles),
                               joinedload(Contract.plan))).first()
        if not c:
            abort(404)
        for r in c.roles:
            r.party
        docs = s.scalars(select(ContractDocument).where(ContractDocument.contract_number == contract_number)
                         .options(joinedload(ContractDocument.document))).all()
        body = None
        if docs:
            p = wfl.LAKE / docs[0].document.storage_path.replace("lake://", "")
            body = p.read_text() if p.exists() else None
        if body is None:
            # serverless file systems are temporary: re-create the schedule from the database
            app_ = s.scalars(select(Application).where(Application.contract_number == contract_number)).first()
            if app_:
                q = wfl.get_quote(s, app_.quote_id)
                body = wfl.render_policy_text(c, q, s.get(wfl.Party, q.prospect_party_id))
        return render_template("policy.html", c=c, docs=docs, body=body)


# ------------------------------------------------------------------ insights / governance
@app.route("/insights")
def insights():
    with SessionLocal() as s:
        models = s.scalars(select(ModelVersion).order_by(ModelVersion.model_name, ModelVersion.model_version_id.desc())).all()
        runs = s.scalars(select(PipelineRun).order_by(PipelineRun.run_id.desc()).limit(10)).all()
        factors = s.execute(text("""
            WITH cur AS (SELECT * FROM analytics.v_current_rating_factor WHERE product_code = 'AH01'),
                 prev AS (SELECT DISTINCT ON (territory_id) territory_id, factor FROM analytics.rating_factor
                          WHERE product_code = 'AH01' AND approved AND effective_date < (SELECT max(effective_date) FROM cur)
                          ORDER BY territory_id, effective_date DESC)
            SELECT t.name, cur.factor, prev.factor AS previous, cur.effective_date, cur.model_version_id,
                   round((cur.factor / nullif(prev.factor, 0) - 1) * 100, 2) AS change_pct
            FROM cur JOIN ods.sales_territory t USING (territory_id) LEFT JOIN prev USING (territory_id)
            ORDER BY abs(coalesce(cur.factor / nullif(prev.factor, 0) - 1, 0)) DESC, cur.factor DESC LIMIT 12""")).all()
        pending = s.execute(text("""SELECT model_version_id, count(*) n, min(effective_date) eff FROM analytics.rating_factor
                                    WHERE NOT approved GROUP BY 1""")).all()
        dq = s.execute(text("""SELECT v.version_id, v.storage_path, r.rule_name, r.passed, r.metric_value
                               FROM lake.dq_result r JOIN lake.dataset_version v USING (version_id)
                               WHERE v.asset_id IN (11, 131) ORDER BY r.checked_at DESC, r.rule_name LIMIT 14""")).all()
        tags = s.execute(text("""SELECT t.tag_value, count(*) n, round(avg(t.confidence), 3) conf, max(m.version_label) v
                                 FROM lake.document_tag t JOIN analytics.model_version m USING (model_version_id)
                                 GROUP BY 1 ORDER BY 2 DESC""")).all()
        return render_template("insights.html", models=models, runs=runs, factors=factors, pending=pending, dq=dq, tags=tags)


@app.post("/insights/scan")
def insights_scan():
    try:
        from datadriven import pipeline
    except ImportError:
        flash("This hosted demo has no machine-learning runtime: the data pipeline (lake scan and re-training) runs "
              "on the data platform, and its results are shown on this page. See RUN_ON_MAC.md to run it.", "error")
        return redirect(url_for("insights"))
    runs = pipeline.scan("MANUAL")
    flash(f"Pipeline scan finished: {len(runs)} run(s) {runs}" if runs else "No new data in the lake", "ok")
    return redirect(url_for("insights"))


@app.post("/insights/approve/<int:model_version_id>")
def insights_approve(model_version_id):
    from datadriven import governance
    try:
        governance.approve(model_version_id, request.form.get("approver", "actuary"))
        flash(f"Model {model_version_id} approved and promoted", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("insights"))


@app.route("/run/<int:run_id>")
def run_view(run_id):
    with SessionLocal() as s:
        r = s.get(PipelineRun, run_id) or abort(404)
        return render_template("run.html", r=r)


# ------------------------------------------------------------------ REST channel
@app.post("/api/quote")
def api_quote():
    j = request.get_json(force=True)
    try:
        with session_scope() as s:
            q = wfl.request_quote(s, name=j["name"], dob=date.fromisoformat(j["dob"]), tax_id=j["tax_id"],
                                  zip5=j["zip5"], line1=j.get("line1", "n/a"), city=j.get("city", "n/a"),
                                  lines=[wfl.LineRequest(l["product"], Decimal(str(l["coverage"])),
                                                         l.get("role", "INSURED")) for l in j["lines"]],
                                  channel=j.get("channel", "WEB"), actor="api")
            return jsonify(quote_id=q.quote_id, status=q.status, total_monthly_premium=str(q.total_monthly_prem),
                           valid_until=str(q.valid_until), model_version_id=q.model_version_id,
                           lines=[{"product": l.product_code, "coverage": str(l.coverage_amount),
                                   "base": str(l.base_rate), "factor": str(l.rating_factor),
                                   "monthly": str(l.monthly_premium)} for l in q.lines])
    except (wfl.WorkflowError, KeyError, ValueError) as e:
        return jsonify(error=str(e)), 400


def main():
    if os.environ.get("EDA_SCHEDULER") == "1":
        from datadriven.scheduler import start_background
        start_background(int(os.environ.get("EDA_SCAN_SECONDS", "60")))
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)


if __name__ == "__main__":
    main()
