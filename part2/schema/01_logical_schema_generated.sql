DROP SCHEMA IF EXISTS eda_v1 CASCADE;
CREATE SCHEMA eda_v1;
SET search_path = eda_v1;

CREATE TABLE account (
  account_id            int PRIMARY KEY,
  company_code          varchar NOT NULL,
  account_name          varchar NOT NULL,
  location_address      varchar NOT NULL,
  employee_count        int,
  activity_status       varchar,
  gm_master_account_id  int REFERENCES account(account_id),
  flex_master_account_id int REFERENCES account(account_id)
);

CREATE TABLE account_alias (
  alias_source          varchar,
  alias_id              varchar,
  account_id            int NOT NULL REFERENCES account(account_id),
  alias_name            varchar,
  consolidation_reason  varchar,
  review_status         varchar,
  PRIMARY KEY (alias_source, alias_id)
);

CREATE TABLE billing_account (
  billing_account_id    int PRIMARY KEY,
  billing_name          varchar NOT NULL,
  billing_address       varchar NOT NULL
);

CREATE TABLE account_billing (
  account_id            int REFERENCES account(account_id),
  billing_account_id    int REFERENCES billing_account(billing_account_id),
  line_of_business      varchar,
  employee_class        varchar,
  payer_type            varchar,
  start_date            date,
  PRIMARY KEY (account_id, billing_account_id, line_of_business, employee_class)
);

CREATE TABLE party (
  party_id              int PRIMARY KEY,
  party_type            varchar NOT NULL,
  name                  varchar NOT NULL,
  date_of_birth         date,
  tax_id                varchar
);

CREATE TABLE account_admin (
  account_id            int REFERENCES account(account_id),
  party_id              int REFERENCES party(party_id),
  admin_role            varchar,
  line_of_business      varchar,
  start_date            date,
  PRIMARY KEY (account_id, party_id, admin_role)
);

CREATE TABLE account_member (
  account_id            int REFERENCES account(account_id),
  party_id              int REFERENCES party(party_id),
  start_date            date,
  end_date              date,
  department            varchar,
  PRIMARY KEY (account_id, party_id, start_date)
);

CREATE TABLE party_relation (
  party_id              int REFERENCES party(party_id),
  related_party_id      int REFERENCES party(party_id),
  relation_type         varchar,
  start_date            date,
  end_date              date,
  PRIMARY KEY (party_id, related_party_id, relation_type)
);

CREATE TABLE associate (
  associate_id          int PRIMARY KEY,
  name                  varchar NOT NULL,
  date_of_birth         date,
  tenure_date           date,
  recruited_by_id       int REFERENCES associate(associate_id),
  broker_id             int REFERENCES associate(associate_id)
);

CREATE TABLE license (
  state                 varchar,
  license_number        varchar,
  line_of_business      varchar,
  associate_id          int NOT NULL REFERENCES associate(associate_id),
  issue_date            date,
  expiration_date       date,
  PRIMARY KEY (state, license_number, line_of_business)
);

CREATE TABLE sales_territory (
  territory_id          int PRIMARY KEY,
  name                  varchar NOT NULL,
  level                 varchar,
  parent_territory_id   int REFERENCES sales_territory(territory_id)
);

CREATE TABLE sitcode (
  sitcode_id            int PRIMARY KEY,
  company_code          varchar NOT NULL,
  writing_number        varchar NOT NULL,
  sit_code              varchar NOT NULL,
  associate_id          int NOT NULL REFERENCES associate(associate_id),
  level                 varchar,
  is_primary_chain      boolean,
  issue_date            date,
  upline_sitcode_id     int REFERENCES sitcode(sitcode_id),
  home_territory_id     int NOT NULL REFERENCES sales_territory(territory_id)
);

CREATE TABLE account_assignment (
  account_id            int REFERENCES account(account_id),
  sitcode_id            int REFERENCES sitcode(sitcode_id),
  role                  varchar,
  start_date            date,
  stop_date             date,
  PRIMARY KEY (account_id, sitcode_id, role, start_date)
);

CREATE TABLE commission_beneficiary (
  associate_id          int REFERENCES associate(associate_id),
  party_id              int REFERENCES party(party_id),
  start_date            date,
  split_percentage      decimal,
  reason                varchar,
  PRIMARY KEY (associate_id, party_id, start_date)
);

CREATE TABLE product (
  product_code          varchar PRIMARY KEY,
  name                  varchar NOT NULL,
  line_of_business      varchar,
  product_type          varchar,
  plan_product_code     varchar REFERENCES product(product_code)
);

CREATE TABLE contract (
  contract_number       varchar PRIMARY KEY,
  contract_type         varchar,
  plan_product_code     varchar NOT NULL REFERENCES product(product_code),
  account_id            int REFERENCES account(account_id),
  issue_date            date,
  status                varchar,
  billing_method        varchar
);

CREATE TABLE contract_benefit (
  contract_number       varchar REFERENCES contract(contract_number),
  benefit_seq           int,
  rider_product_code    varchar REFERENCES product(product_code),
  effective_date        date,
  termination_date      date,
  annual_premium        decimal,
  credit_territory_id   int NOT NULL REFERENCES sales_territory(territory_id),
  PRIMARY KEY (contract_number, benefit_seq)
);

CREATE TABLE party_role (
  party_role_id         int PRIMARY KEY,
  party_id              int NOT NULL REFERENCES party(party_id),
  contract_number       varchar NOT NULL REFERENCES contract(contract_number),
  role                  varchar NOT NULL,
  benefit_seq           int,
  start_date            date,
  end_date              date,
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES contract_benefit(contract_number, benefit_seq)
);

CREATE TABLE benefit_agent (
  contract_number       varchar,
  benefit_seq           int,
  sitcode_id            int REFERENCES sitcode(sitcode_id),
  agent_role            varchar,
  start_date            date,
  end_date              date,
  commission_rate       decimal,
  PRIMARY KEY (contract_number, benefit_seq, sitcode_id, agent_role, start_date),
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES contract_benefit(contract_number, benefit_seq)
);

CREATE TABLE claim (
  claim_number          varchar PRIMARY KEY,
  contract_number       varchar NOT NULL,
  benefit_seq           int NOT NULL,
  claimant_party_id     int NOT NULL REFERENCES party(party_id),
  claim_date            date,
  amount                decimal,
  status                varchar,
  FOREIGN KEY (contract_number, benefit_seq) REFERENCES contract_benefit(contract_number, benefit_seq)
);
