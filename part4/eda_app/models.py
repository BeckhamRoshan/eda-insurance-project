"""Object-relational mapping of the EDA operational data store (ODS) and analytics schemas.

The classes map onto the tables that were created and physically optimised in Part III
(part3/physical/10_physical_schema.sql) plus the Part IV additions
(part4/sql/20_part4_workflow.sql).  The schema stays owned by the SQL scripts
(database-first mapping); SQLAlchemy never issues DDL against these tables.
Partitioned tables (ods.quote, ods.quote_line, ods.claim) are mapped like ordinary
tables: PostgreSQL routes each INSERT to the right partition.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (Sequence, BigInteger, Boolean, Date, DateTime, ForeignKey, ForeignKeyConstraint, Integer,
                        Numeric, SmallInteger, String, Text, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ----------------------------------------------------------------- reference
class State(Base):
    __tablename__ = "state"
    __table_args__ = {"schema": "ref"}
    state_fips: Mapped[str] = mapped_column(String(2), primary_key=True)
    state_code: Mapped[str] = mapped_column(String(2))
    state_name: Mapped[str] = mapped_column(String(60))


class County(Base):
    __tablename__ = "county"
    __table_args__ = {"schema": "ref"}
    county_fips: Mapped[str] = mapped_column(String(5), primary_key=True)
    state_fips: Mapped[str] = mapped_column(ForeignKey("ref.state.state_fips"))
    county_name: Mapped[str] = mapped_column(String(80))
    state: Mapped[State] = relationship(lazy="joined")       # always needed with a county

    @property
    def label(self) -> str:
        return f"{self.county_name}, {self.state.state_code}"


class ZipCode(Base):
    __tablename__ = "zip_code"
    __table_args__ = {"schema": "ref"}
    zip5: Mapped[str] = mapped_column(String(5), primary_key=True)
    state_fips: Mapped[str] = mapped_column(String(2))
    primary_city: Mapped[Optional[str]] = mapped_column(String(60))


class ZipCounty(Base):
    __tablename__ = "zip_county"
    __table_args__ = {"schema": "ref"}
    zip5: Mapped[str] = mapped_column(ForeignKey("ref.zip_code.zip5"), primary_key=True)
    county_fips: Mapped[str] = mapped_column(ForeignKey("ref.county.county_fips"), primary_key=True)
    res_ratio: Mapped[Decimal] = mapped_column(Numeric(7, 6))
    county: Mapped[County] = relationship()


class Address(Base):
    __tablename__ = "address"
    __table_args__ = {"schema": "ref"}
    address_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    zip5: Mapped[str] = mapped_column(ForeignKey("ref.zip_code.zip5"))
    county_fips: Mapped[Optional[str]] = mapped_column(ForeignKey("ref.county.county_fips"))
    line1: Mapped[str] = mapped_column(String(120))
    line2: Mapped[Optional[str]] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(60))
    county: Mapped[Optional[County]] = relationship()


# ----------------------------------------------------------------- parties
class Party(Base):
    __tablename__ = "party"
    __table_args__ = {"schema": "ods"}
    party_id: Mapped[int] = mapped_column(BigInteger, Sequence("party_id_seq", schema="ods"), primary_key=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    party_type: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(120))
    tax_id_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    addresses: Mapped[List["PartyAddress"]] = relationship(back_populates="party")

    def age_on(self, d: date) -> Optional[int]:
        if not self.date_of_birth:
            return None
        b = self.date_of_birth
        return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


class PartyAddress(Base):
    __tablename__ = "party_address"
    __table_args__ = {"schema": "ods"}
    party_id: Mapped[int] = mapped_column(ForeignKey("ods.party.party_id"), primary_key=True)
    address_type: Mapped[str] = mapped_column(String(10), primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, primary_key=True)
    address_id: Mapped[int] = mapped_column(ForeignKey("ref.address.address_id"))
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    party: Mapped[Party] = relationship(back_populates="addresses")
    address: Mapped[Address] = relationship()


# ----------------------------------------------------------------- sales organisation
class SalesTerritory(Base):
    __tablename__ = "sales_territory"
    __table_args__ = {"schema": "ods"}
    territory_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    parent_territory_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ods.sales_territory.territory_id"))
    name: Mapped[str] = mapped_column(String(80))
    level: Mapped[str] = mapped_column(String(10))


class TerritoryCounty(Base):
    __tablename__ = "territory_county"
    __table_args__ = {"schema": "ods"}
    territory_id: Mapped[int] = mapped_column(ForeignKey("ods.sales_territory.territory_id"), primary_key=True)
    county_fips: Mapped[str] = mapped_column(ForeignKey("ref.county.county_fips"), primary_key=True)
    territory: Mapped[SalesTerritory] = relationship()


class Sitcode(Base):
    __tablename__ = "sitcode"
    __table_args__ = {"schema": "ods"}
    sitcode_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    home_territory_id: Mapped[int] = mapped_column(ForeignKey("ods.sales_territory.territory_id"))
    writing_number: Mapped[str] = mapped_column(String(20))
    sit_code: Mapped[str] = mapped_column(String(10))
    level: Mapped[Optional[str]] = mapped_column(String(10))


# ----------------------------------------------------------------- products and rates
class Product(Base):
    __tablename__ = "product"
    __table_args__ = {"schema": "ods"}
    product_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    lob_code: Mapped[str] = mapped_column(String(10))
    product_type: Mapped[str] = mapped_column(String(5))
    plan_product_code: Mapped[Optional[str]] = mapped_column(ForeignKey("ods.product.product_code"))


class ProductRate(Base):
    __tablename__ = "product_rate"
    __table_args__ = {"schema": "ods"}
    product_code: Mapped[str] = mapped_column(ForeignKey("ods.product.product_code"), primary_key=True)
    age_min: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    effective_date: Mapped[date] = mapped_column(Date, primary_key=True)
    age_max: Mapped[int] = mapped_column(SmallInteger)
    rate_per_1000: Mapped[Decimal] = mapped_column(Numeric(8, 4))


# ----------------------------------------------------------------- quote-to-policy workflow
class Quote(Base):
    __tablename__ = "quote"
    __table_args__ = {"schema": "ods"}
    quote_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    prospect_party_id: Mapped[int] = mapped_column(ForeignKey("ods.party.party_id"))
    account_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    sitcode_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ods.sitcode.sitcode_id"))
    territory_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ods.sales_territory.territory_id"))
    model_version_id: Mapped[Optional[int]] = mapped_column(Integer)
    rating_factor_effective: Mapped[Optional[date]] = mapped_column(Date)
    valid_until: Mapped[date] = mapped_column(Date)
    total_monthly_prem: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    county_fips: Mapped[str] = mapped_column(ForeignKey("ref.county.county_fips"))
    status: Mapped[str] = mapped_column(String(20))
    channel: Mapped[str] = mapped_column(String(10))

    prospect: Mapped[Party] = relationship()
    county: Mapped[County] = relationship()
    territory: Mapped[Optional[SalesTerritory]] = relationship()
    lines: Mapped[List["QuoteLine"]] = relationship(back_populates="quote", order_by="QuoteLine.line_no",
                                                    cascade="all, delete-orphan")
    application: Mapped[Optional["Application"]] = relationship(back_populates="quote", uselist=False)


class QuoteLine(Base):
    __tablename__ = "quote_line"
    __table_args__ = (ForeignKeyConstraint(["quote_id", "requested_at"], ["ods.quote.quote_id", "ods.quote.requested_at"]),
                      {"schema": "ods"})
    quote_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    line_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    coverage_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    base_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    rating_factor: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    monthly_premium: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    insured_role: Mapped[str] = mapped_column(String(20))
    product_code: Mapped[str] = mapped_column(ForeignKey("ods.product.product_code"))
    quote: Mapped[Quote] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship(lazy="joined")


class Application(Base):
    __tablename__ = "application"
    __table_args__ = (ForeignKeyConstraint(["quote_id", "quote_requested_at"], ["ods.quote.quote_id", "ods.quote.requested_at"]),
                      {"schema": "ods"})
    application_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    quote_id: Mapped[int] = mapped_column(BigInteger)
    quote_requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[Optional[int]] = mapped_column(BigInteger)
    contract_number: Mapped[Optional[str]] = mapped_column(ForeignKey("ods.contract.contract_number"))
    uw_decision: Mapped[Optional[str]] = mapped_column(String(20))
    decision_reason: Mapped[Optional[str]] = mapped_column(String(200))
    disclosed_conditions: Mapped[Optional[str]] = mapped_column(String(60))
    tobacco_use: Mapped[Optional[bool]] = mapped_column(Boolean)
    rules_fired: Mapped[Optional[str]] = mapped_column(String(200))
    quote: Mapped[Quote] = relationship(back_populates="application")
    contract: Mapped[Optional["Contract"]] = relationship()


class Contract(Base):
    __tablename__ = "contract"
    __table_args__ = {"schema": "ods"}
    contract_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    account_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    issue_date: Mapped[date] = mapped_column(Date)
    plan_product_code: Mapped[str] = mapped_column(ForeignKey("ods.product.product_code"))
    status: Mapped[str] = mapped_column(String(20))
    billing_method: Mapped[Optional[str]] = mapped_column(String(20))
    benefits: Mapped[List["ContractBenefit"]] = relationship(back_populates="contract",
                                                             order_by="ContractBenefit.benefit_seq",
                                                             cascade="all, delete-orphan")
    roles: Mapped[List["PartyRole"]] = relationship(back_populates="contract", viewonly=True)
    plan: Mapped[Product] = relationship()


class ContractBenefit(Base):
    __tablename__ = "contract_benefit"
    __table_args__ = {"schema": "ods"}
    contract_number: Mapped[str] = mapped_column(ForeignKey("ods.contract.contract_number"), primary_key=True)
    benefit_seq: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    credit_territory_id: Mapped[int] = mapped_column(ForeignKey("ods.sales_territory.territory_id"))
    effective_date: Mapped[date] = mapped_column(Date)
    termination_date: Mapped[Optional[date]] = mapped_column(Date)
    annual_premium: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    rider_product_code: Mapped[Optional[str]] = mapped_column(ForeignKey("ods.product.product_code"))
    contract: Mapped[Contract] = relationship(back_populates="benefits")


class PartyRole(Base):
    __tablename__ = "party_role"
    __table_args__ = (ForeignKeyConstraint(["contract_number", "benefit_seq"],
                                           ["ods.contract_benefit.contract_number", "ods.contract_benefit.benefit_seq"]),
                      {"schema": "ods"})
    party_role_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    party_id: Mapped[int] = mapped_column(ForeignKey("ods.party.party_id"))
    contract_number: Mapped[str] = mapped_column(ForeignKey("ods.contract.contract_number"))
    benefit_seq: Mapped[Optional[int]] = mapped_column(SmallInteger)
    role: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    party: Mapped[Party] = relationship()
    contract: Mapped[Contract] = relationship(back_populates="roles")


class BenefitAgent(Base):
    __tablename__ = "benefit_agent"
    __table_args__ = (ForeignKeyConstraint(["contract_number", "benefit_seq"],
                                           ["ods.contract_benefit.contract_number", "ods.contract_benefit.benefit_seq"]),
                      {"schema": "ods"})
    contract_number: Mapped[str] = mapped_column(String(20), primary_key=True)
    benefit_seq: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    sitcode_id: Mapped[int] = mapped_column(ForeignKey("ods.sitcode.sitcode_id"), primary_key=True)
    agent_role: Mapped[str] = mapped_column(String(20), primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, primary_key=True)
    commission_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))


class UwRule(Base):
    __tablename__ = "uw_rule"
    __table_args__ = {"schema": "ods"}
    rule_code: Mapped[str] = mapped_column(String(30), primary_key=True)
    priority: Mapped[int] = mapped_column(SmallInteger)
    applies_to: Mapped[str] = mapped_column(String(20))
    rule_kind: Mapped[str] = mapped_column(String(20))
    threshold: Mapped[Optional[Decimal]] = mapped_column(Numeric)
    outcome: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean)


class WorkflowEvent(Base):
    __tablename__ = "workflow_event"
    __table_args__ = {"schema": "ods"}
    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    case_type: Mapped[str] = mapped_column(String(20))
    case_id: Mapped[str] = mapped_column(String(40))
    activity: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(60))
    from_state: Mapped[Optional[str]] = mapped_column(String(20))
    to_state: Mapped[Optional[str]] = mapped_column(String(20))
    model_version_id: Mapped[Optional[int]] = mapped_column(Integer)
    details: Mapped[Optional[dict]] = mapped_column(JSONB)


# ----------------------------------------------------------------- lake (documents)
class Document(Base):
    __tablename__ = "document"
    __table_args__ = {"schema": "lake"}
    document_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    asset_id: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    retain_until: Mapped[Optional[date]] = mapped_column(Date)
    document_type: Mapped[str] = mapped_column(String(20))
    sha256: Mapped[str] = mapped_column(String(64))
    classification: Mapped[str] = mapped_column(String(15))
    mime_type: Mapped[str] = mapped_column(String(60))
    language: Mapped[Optional[str]] = mapped_column(String(5))
    storage_path: Mapped[str] = mapped_column(Text, unique=True)


class ContractDocument(Base):
    __tablename__ = "contract_document"
    __table_args__ = {"schema": "lake"}
    contract_number: Mapped[str] = mapped_column(ForeignKey("ods.contract.contract_number"), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("lake.document.document_id"), primary_key=True)
    document: Mapped[Document] = relationship()


class DatasetVersion(Base):
    __tablename__ = "dataset_version"
    __table_args__ = {"schema": "lake"}
    version_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    asset_id: Mapped[int] = mapped_column(Integer)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    period_start: Mapped[Optional[date]] = mapped_column(Date)
    period_end: Mapped[Optional[date]] = mapped_column(Date)
    row_count: Mapped[Optional[int]] = mapped_column(BigInteger)
    sha256: Mapped[Optional[str]] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)


# ----------------------------------------------------------------- analytics (model outputs)
class ModelVersion(Base):
    __tablename__ = "model_version"
    __table_args__ = {"schema": "analytics"}
    model_version_id: Mapped[int] = mapped_column(Integer, primary_key=True, server_default=text("DEFAULT"))
    model_name: Mapped[str] = mapped_column(String(80))
    trained_on_version_id: Mapped[Optional[int]] = mapped_column(ForeignKey("lake.dataset_version.version_id"))
    approved_by: Mapped[Optional[str]] = mapped_column(String(80))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    fairness_review_ref: Mapped[Optional[str]] = mapped_column(Text)
    version_label: Mapped[Optional[str]] = mapped_column(String(20))
    algorithm: Mapped[Optional[str]] = mapped_column(String(80))
    model_status: Mapped[Optional[str]] = mapped_column(String(12))
    metrics: Mapped[Optional[dict]] = mapped_column(JSONB)
    artifact_path: Mapped[Optional[str]] = mapped_column(Text)
    promoted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    champion: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    trained_on: Mapped[Optional[DatasetVersion]] = relationship()


class RatingFactor(Base):
    __tablename__ = "rating_factor"
    __table_args__ = {"schema": "analytics"}
    product_code: Mapped[str] = mapped_column(ForeignKey("ods.product.product_code"), primary_key=True)
    territory_id: Mapped[int] = mapped_column(ForeignKey("ods.sales_territory.territory_id"), primary_key=True)
    effective_date: Mapped[date] = mapped_column(Date, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("analytics.model_version.model_version_id"))
    factor: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    driver_measures: Mapped[Optional[str]] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean)
    model_version: Mapped[ModelVersion] = relationship()


class CountyRiskScore(Base):
    __tablename__ = "county_risk_score"
    __table_args__ = {"schema": "analytics"}
    county_fips: Mapped[str] = mapped_column(ForeignKey("ref.county.county_fips"), primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("analytics.model_version.model_version_id"), primary_key=True)
    scored_at: Mapped[date] = mapped_column(Date)
    predicted_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    actual_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    high_risk_prob: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    residual_z: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    cluster_id: Mapped[Optional[int]] = mapped_column(SmallInteger)
    risk_tier: Mapped[Optional[str]] = mapped_column(String(8))


class PipelineRun(Base):
    __tablename__ = "pipeline_run"
    __table_args__ = {"schema": "analytics"}
    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=text("DEFAULT"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    trigger_kind: Mapped[str] = mapped_column(String(20))
    trigger_detail: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), server_default=text("'RUNNING'"))
    new_version_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    candidate_model_id: Mapped[Optional[int]] = mapped_column(Integer)
    champion_model_id: Mapped[Optional[int]] = mapped_column(Integer)
    gate_result: Mapped[Optional[dict]] = mapped_column(JSONB)
    log: Mapped[Optional[str]] = mapped_column(Text)
