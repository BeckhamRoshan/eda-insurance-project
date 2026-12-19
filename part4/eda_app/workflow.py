"""Quote-to-policy workflow: the activities of the BPMN process (report Figure 4.2) as code.

Process (one case = one quote):
  UC-1 Request quote -> UC-2 Capture applicant -> UC-3 Rate (reads ML territory factor)
  -> UC-4 Offer / accept -> UC-5 Submit application -> UC-6 Underwrite (business rules,
  reads ML county scores) -> [UC-6a manual review] -> UC-7 Issue policy -> UC-8 Billing
  -> UC-9 Policy document in the lake.

Every activity runs inside one database transaction (the caller's session) and writes
one row to ods.workflow_event, so each case has a complete, timestamped audit trail
with the model version that influenced it.
"""
import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from .models import (Address, Application, BenefitAgent, Contract, ContractBenefit, ContractDocument,
                     CountyRiskScore, Document, ModelVersion, Party, PartyAddress, PartyRole, Product,
                     ProductRate, Quote, QuoteLine, Sitcode, TerritoryCounty, SalesTerritory, UwRule,
                     WorkflowEvent, ZipCounty)

import os
LAKE = Path(os.environ.get("EDA_LAKE_DIR") or
            ("/tmp/lake" if os.environ.get("VERCEL") else Path(__file__).resolve().parents[1] / "lake"))
TOKEN_SALT = "vault"            # stands in for the tokenisation service of Part II (no raw SSNs stored)
QUOTE_VALID_DAYS = 30
CENT = Decimal("0.01")


class WorkflowError(Exception):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def log_event(s: Session, case_type: str, case_id, activity: str, actor: str,
              from_state=None, to_state=None, model_version_id=None, **details):
    s.add(WorkflowEvent(case_type=case_type, case_id=str(case_id), activity=activity, actor=actor,
                        from_state=from_state, to_state=to_state, model_version_id=model_version_id,
                        details=details or None))


# ------------------------------------------------------------------ UC-2 applicant
def tokenize(tax_id: str) -> str:
    return "tok_" + hashlib.md5((tax_id.strip() + TOKEN_SALT).encode()).hexdigest()


def county_for_zip(s: Session, zip5: str) -> ZipCounty:
    zc = s.scalars(select(ZipCounty).where(ZipCounty.zip5 == zip5)
                   .order_by(ZipCounty.res_ratio.desc()).limit(1)).first()
    if not zc:
        raise WorkflowError(f"Unknown ZIP code {zip5}")
    return zc


def find_or_create_party(s: Session, name: str, dob: date, tax_id: str, zip5: str, line1: str, city: str):
    token = tokenize(tax_id)
    party = s.scalars(select(Party).where(Party.tax_id_token == token)).first()       # W1: hash index
    created = party is None
    zc = county_for_zip(s, zip5)
    if created:
        party = Party(party_type="PERSON", name=name, date_of_birth=dob, tax_id_token=token)
        s.add(party)
        s.flush()
        addr = Address(zip5=zip5, county_fips=zc.county_fips, line1=line1, city=city)
        s.add(addr)
        s.flush()
        s.add(PartyAddress(party_id=party.party_id, address_id=addr.address_id, address_type="HOME",
                           start_date=date.today()))
    return party, zc.county_fips, created


def district_for_county(s: Session, county_fips: str) -> Optional[int]:
    return s.scalar(select(TerritoryCounty.territory_id)
                    .join(SalesTerritory, SalesTerritory.territory_id == TerritoryCounty.territory_id)
                    .where(TerritoryCounty.county_fips == county_fips, SalesTerritory.level == "DISTRICT")
                    .limit(1))


# ------------------------------------------------------------------ UC-3 rating
@dataclass
class LineRequest:
    product_code: str
    coverage: Decimal
    insured_role: str = "INSURED"


@dataclass
class PricedLine:
    product_code: str
    coverage: Decimal
    insured_role: str
    rate_per_1000: Decimal
    base_monthly: Decimal
    factor: Decimal
    factor_effective: Optional[date]
    model_version_id: Optional[int]
    monthly: Decimal


def base_rate(s: Session, product_code: str, age: int, on: date) -> Decimal:
    r = s.scalars(select(ProductRate)
                  .where(ProductRate.product_code == product_code, ProductRate.age_min <= age,
                         ProductRate.age_max >= age, ProductRate.effective_date <= on)
                  .order_by(ProductRate.effective_date.desc()).limit(1)).first()
    if not r:
        raise WorkflowError(f"No rate for {product_code} at age {age}")
    return r.rate_per_1000


def current_factor(s: Session, product_code: str, territory_id: Optional[int], on: date):
    """Approved ML territory factor in force on the quote date (W6b).

    Uses the primary key (product_code, territory_id, effective_date) with a backward
    index scan + LIMIT 1.  Riders take the factor of their plan.  Products without an
    approved factor (e.g. Life) are rated at 1.0 and the line is flagged.
    """
    plan = s.scalar(select(func.coalesce(Product.plan_product_code, Product.product_code))
                    .where(Product.product_code == product_code))
    if territory_id is None:
        return Decimal("1"), None, None
    row = s.execute(text("""
        SELECT factor, effective_date, model_version_id FROM analytics.rating_factor
        WHERE product_code = :p AND territory_id = :t AND approved AND effective_date <= :d
        ORDER BY effective_date DESC LIMIT 1"""), {"p": plan, "t": territory_id, "d": on}).first()
    if not row:
        return Decimal("1"), None, None
    return Decimal(row.factor), row.effective_date, row.model_version_id


def price_lines(s: Session, lines: List[LineRequest], age: int, territory_id, on: date) -> List[PricedLine]:
    out = []
    for ln in lines:
        rate = base_rate(s, ln.product_code, age, on)
        base = (Decimal(ln.coverage) / 1000 * rate).quantize(CENT, ROUND_HALF_UP)
        f, eff, mv = current_factor(s, ln.product_code, territory_id, on)
        out.append(PricedLine(ln.product_code, Decimal(ln.coverage), ln.insured_role, rate, base, f, eff, mv,
                              (base * f).quantize(CENT, ROUND_HALF_UP)))
    return out


# ------------------------------------------------------------------ UC-1 / UC-3 / UC-4
def request_quote(s: Session, *, name, dob: date, tax_id, zip5, line1, city, lines: List[LineRequest],
                  channel="WEB", sitcode_id=None, actor="web-portal") -> Quote:
    if not lines:
        raise WorkflowError("At least one coverage line is required")
    plans = [l for l in lines if s.get(Product, l.product_code).product_type == "PLAN"]
    if len(plans) != 1:
        raise WorkflowError("A quote has exactly one plan; riders must belong to that plan")
    for l in lines:
        p = s.get(Product, l.product_code)
        if p.product_type == "RIDER" and p.plan_product_code != plans[0].product_code:
            raise WorkflowError(f"Rider {p.product_code} does not belong to plan {plans[0].product_code}")
    party, county_fips, created = find_or_create_party(s, name, dob, tax_id, zip5, line1, city)
    today = date.today()
    age = party.age_on(today)
    territory_id = district_for_county(s, county_fips)
    priced = price_lines(s, lines, age, territory_id, today)
    ts = now()
    qid = s.scalar(text("SELECT nextval('ods.quote_id_seq')"))
    mv = next((p.model_version_id for p in priced if p.model_version_id), None)
    eff = next((p.factor_effective for p in priced if p.factor_effective), None)
    q = Quote(quote_id=qid, requested_at=ts, prospect_party_id=party.party_id, sitcode_id=sitcode_id,
              territory_id=territory_id, model_version_id=mv, rating_factor_effective=eff,
              valid_until=today + timedelta(days=QUOTE_VALID_DAYS),
              total_monthly_prem=sum(p.monthly for p in priced), county_fips=county_fips,
              status="RATED", channel=channel)
    for i, p in enumerate(priced, start=1):
        q.lines.append(QuoteLine(line_no=i, coverage_amount=p.coverage, base_rate=p.base_monthly,
                                 rating_factor=p.factor, monthly_premium=p.monthly,
                                 insured_role=p.insured_role, product_code=p.product_code))
    s.add(q)
    s.flush()
    log_event(s, "QUOTE", qid, "UC-2 Capture applicant", actor, None, None,
              party_id=party.party_id, new_party=created, county=county_fips)
    log_event(s, "QUOTE", qid, "UC-3 Rate quote", "rating-service", None, "RATED", mv,
              territory_id=territory_id, age=age,
              lines=[{"product": p.product_code, "base": str(p.base_monthly), "factor": str(p.factor),
                      "factor_effective": str(p.factor_effective), "monthly": str(p.monthly)} for p in priced])
    q.status = "OFFERED"
    log_event(s, "QUOTE", qid, "UC-4 Present offer", actor, "RATED", "OFFERED",
              valid_until=str(q.valid_until), total=str(q.total_monthly_prem))
    return q


def get_quote(s: Session, quote_id: int) -> Quote:
    q = s.scalars(select(Quote).where(Quote.quote_id == quote_id)
                  .options(selectinload(Quote.lines), selectinload(Quote.application))).first()
    if not q:
        raise WorkflowError(f"Quote {quote_id} not found")
    return q


def respond_to_offer(s: Session, q: Quote, accept: bool, actor="prospect") -> Quote:
    if q.status != "OFFERED":
        raise WorkflowError(f"Quote {q.quote_id} is {q.status}, not OFFERED")
    if date.today() > q.valid_until:
        q.status = "EXPIRED"
        log_event(s, "QUOTE", q.quote_id, "UC-4 Offer expired", "system", "OFFERED", "EXPIRED")
        return q
    old, q.status = q.status, ("ACCEPTED" if accept else "DECLINED")
    log_event(s, "QUOTE", q.quote_id, "UC-4 Respond to offer", actor, old, q.status)
    return q


# ------------------------------------------------------------------ UC-5 / UC-6 underwriting
def champion_id(s: Session, model_name: str) -> Optional[int]:
    return s.scalar(select(ModelVersion.model_version_id)
                    .where(ModelVersion.model_name == model_name, ModelVersion.champion))


def county_risk(s: Session, county_fips: str):
    m1, m2 = champion_id(s, "county_diabetes_prevalence"), champion_id(s, "county_high_chronic_burden")
    r1 = s.get(CountyRiskScore, (county_fips, m1)) if m1 else None
    r2 = s.get(CountyRiskScore, (county_fips, m2)) if m2 else None
    return {"m1_id": m1, "m2_id": m2,
            "predicted_diabetes": float(r1.predicted_value) if r1 and r1.predicted_value is not None else None,
            "residual_z": float(r1.residual_z) if r1 and r1.residual_z is not None else None,
            "segment": r1.cluster_id if r1 else None,
            "p_high": float(r2.high_risk_prob) if r2 and r2.high_risk_prob is not None else None,
            "tier": r2.risk_tier if r2 else None}


def existing_coverage(s: Session, party_id: int) -> Decimal:
    """Coverage already issued to the party (accumulation rule R04)."""
    return s.scalar(text("""
        SELECT coalesce(sum(ql.coverage_amount), 0)
        FROM ods.application a
        JOIN ods.quote q       ON q.quote_id = a.quote_id AND q.requested_at = a.quote_requested_at
        JOIN ods.quote_line ql ON ql.quote_id = q.quote_id AND ql.requested_at = q.requested_at
        WHERE q.prospect_party_id = :p AND a.contract_number IS NOT NULL"""), {"p": party_id}) or Decimal(0)


def evaluate_rules(s: Session, q: Quote, app: Application):
    party = s.get(Party, q.prospect_party_id)
    age = party.age_on(date.today())
    products = {l.product_code for l in q.lines}
    max_cov = max(l.coverage_amount for l in q.lines)
    total_cov = sum(l.coverage_amount for l in q.lines) + existing_coverage(s, party.party_id)
    disclosed = set(filter(None, (app.disclosed_conditions or "").split(",")))
    risk = county_risk(s, q.county_fips)
    fired = []
    for r in s.scalars(select(UwRule).where(UwRule.active).order_by(UwRule.priority)):
        if r.applies_to != "ALL" and r.applies_to not in products:
            continue
        t = r.threshold
        hit = {
            "MIN_AGE": lambda: age is not None and age < t,
            "MAX_AGE": lambda: age is not None and age > t,
            "MAX_COVERAGE": lambda: max_cov > t,
            "ACCUMULATION": lambda: total_cov > t,
            "DISCLOSED_CONDITION": lambda: bool(disclosed) and (r.applies_to != "AH02R1" or "DIAB" in disclosed),
            "COUNTY_ANOMALY": lambda: risk["residual_z"] is not None and abs(risk["residual_z"]) >= float(t),
            "COUNTY_TIER": lambda: risk["tier"] == "HIGH",
        }[r.rule_kind]()
        if hit:
            fired.append(r)
    if any(r.outcome == "DECLINE" for r in fired):
        decision = "DECLINE"
    elif fired:
        decision = "REFER"
    else:
        decision = "AUTO_APPROVE"
    return decision, fired, risk


def submit_application(s: Session, q: Quote, disclosed: List[str], tobacco: bool, actor="prospect") -> Application:
    if q.status != "ACCEPTED":
        raise WorkflowError("Only an accepted quote can become an application")
    if q.application is not None:
        raise WorkflowError("An application already exists for this quote")
    app = Application(quote_id=q.quote_id, quote_requested_at=q.requested_at, submitted_at=now(),
                      disclosed_conditions=",".join(sorted(disclosed)) or None, tobacco_use=tobacco)
    s.add(app)
    s.flush()
    q.application = app
    log_event(s, "APPLICATION", app.application_id, "UC-5 Submit application", actor, None, "SUBMITTED",
              quote_id=q.quote_id, disclosed=disclosed, tobacco=tobacco)
    decision, fired, risk = evaluate_rules(s, q, app)
    app.uw_decision = decision
    app.rules_fired = ",".join(r.rule_code for r in fired) or None
    app.decision_reason = "; ".join(r.description for r in fired)[:200] or "All rules passed"
    if decision != "REFER":
        app.decided_at = now()
    log_event(s, "APPLICATION", app.application_id, "UC-6 Automated underwriting", "rules-engine",
              "SUBMITTED", decision, risk["m2_id"] or risk["m1_id"],
              rules_fired=[r.rule_code for r in fired], county_risk=risk)
    if decision == "AUTO_APPROVE":
        issue_policy(s, app, actor="system")
    return app


def underwriter_decision(s: Session, app: Application, approve: bool, underwriter: str, note: str = ""):
    if app.uw_decision != "REFER":
        raise WorkflowError(f"Application {app.application_id} is not in the referral queue")
    old = app.uw_decision
    app.uw_decision = "APPROVE" if approve else "DECLINE"
    app.decided_at = now()
    app.decision_reason = (f"{underwriter}: {note}" if note else f"Decided by {underwriter}")[:200]
    log_event(s, "APPLICATION", app.application_id, "UC-6a Manual underwriting", underwriter, old,
              app.uw_decision, note=note)
    if approve:
        issue_policy(s, app, actor=underwriter)
    return app


# ------------------------------------------------------------------ UC-7 / UC-8 / UC-9 issue
def issue_policy(s: Session, app: Application, actor="system") -> Contract:
    q = app.quote
    plan_line = next(l for l in q.lines if l.product.product_type == "PLAN")
    cno = "P" + str(s.scalar(text("SELECT nextval('ods.contract_no_seq')"))).zfill(9)
    today = date.today()
    c = Contract(contract_number=cno, account_id=q.account_id, issue_date=today,
                 plan_product_code=plan_line.product_code, status="INFORCE",
                 billing_method="PAYROLL" if q.account_id else "EFT")
    territory = q.territory_id or 1
    for seq, l in enumerate(sorted(q.lines, key=lambda x: (x.product.product_type != "PLAN", x.line_no)), start=1):
        c.benefits.append(ContractBenefit(benefit_seq=seq, credit_territory_id=territory, effective_date=today,
                                          annual_premium=(l.monthly_premium * 12).quantize(CENT),
                                          rider_product_code=None if l.product.product_type == "PLAN" else l.product_code))
    s.add(c)
    s.flush()
    s.add_all([PartyRole(party_id=q.prospect_party_id, contract_number=cno, benefit_seq=None, role="OWNER", start_date=today),
               PartyRole(party_id=q.prospect_party_id, contract_number=cno, benefit_seq=1, role="INSURED", start_date=today),
               PartyRole(party_id=q.prospect_party_id, contract_number=cno, benefit_seq=None, role="PAYER", start_date=today)])
    if q.sitcode_id:
        for b in c.benefits:
            s.add(BenefitAgent(contract_number=cno, benefit_seq=b.benefit_seq, sitcode_id=q.sitcode_id,
                               agent_role="WRITING", start_date=today, commission_rate=Decimal("0.1500")))
    app.contract_number = cno
    log_event(s, "CONTRACT", cno, "UC-7 Issue policy", actor, None, "INFORCE",
              q.model_version_id, application_id=app.application_id, quote_id=q.quote_id,
              annual_premium=str(sum(b.annual_premium for b in c.benefits)))
    log_event(s, "CONTRACT", cno, "UC-8 Set up billing", "billing-service", None, c.billing_method,
              first_premium=str(q.total_monthly_prem))
    # UC-9: the policy schedule goes to the lake as a document, linked to the contract
    party = s.get(Party, q.prospect_party_id)
    body = render_policy_text(c, q, party)
    rel = f"curated/policy_documents/{today:%Y/%m}/{cno}.txt"
    path = LAKE / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    doc = Document(asset_id=None, document_type="POLICY_PDF", sha256=hashlib.sha256(body.encode()).hexdigest(),
                   classification="CONFIDENTIAL", mime_type="text/plain", language="en",
                   retain_until=today + timedelta(days=3650), storage_path=f"lake://{rel}")
    s.add(doc)
    s.flush()
    s.add(ContractDocument(contract_number=cno, document_id=doc.document_id))
    log_event(s, "CONTRACT", cno, "UC-9 Deliver policy document", "document-service", None, None,
              document_id=doc.document_id, path=str(rel))
    return c


def render_policy_text(c: Contract, q: Quote, party: Party) -> str:
    lines = [f"POLICY SCHEDULE  {c.contract_number}", f"Owner / insured: {party.name}",
             f"Issue date: {c.issue_date}", f"Billing: {c.billing_method}", "",
             "Benefit  Product   Coverage     Monthly premium  Territory factor"]
    for l in q.lines:
        lines.append(f"  {l.line_no:<6} {l.product_code:<9} {l.coverage_amount:>10,.0f}   {l.monthly_premium:>10}"
                     f"       {l.rating_factor}")
    lines += ["", f"Total monthly premium: {q.total_monthly_prem}",
              f"Priced with model version {q.model_version_id} (factor effective {q.rating_factor_effective})"]
    return "\n".join(lines) + "\n"
