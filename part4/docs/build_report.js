const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, AlignmentType, HeadingLevel,
  WidthType, ShadingType, BorderStyle, PageBreak, TableOfContents, Footer, PageNumber, LevelFormat, ExternalHyperlink,
} = require("docx");

const DOCS = "/home/claude/repo/part4/docs";
const SIZES = JSON.parse(fs.readFileSync("/home/claude/imgsizes.json"));
const FONT = "Times New Roman";
const GH = "https://github.com/beckhamroshan/eda-insurance-project";

let fig = 0, tab = 0;
const children = [];
const P = (text, opts = {}) => new Paragraph({ spacing: { after: 120, line: 276 }, alignment: AlignmentType.JUSTIFIED, ...opts,
  children: runs(text) });
function runs(text) {
  // **bold** and `code` markup
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun(text.slice(last, m.index)));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Courier New", size: 19 }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun(text.slice(last)));
  return out;
}
const H1 = (t) => children.push(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] }));
const H2 = (t) => children.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] }));
const p = (t) => children.push(P(t));
const bullets = (items) => items.forEach((t) => children.push(new Paragraph({ numbering: { reference: "b", level: 0 },
  spacing: { after: 60, line: 264 }, children: runs(t) })));
const caption = (t) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
  children: [new TextRun({ text: t, italics: true, size: 20 })] });

function image(file, title, maxW = 6.5, maxH = 8.2) {
  const [w, h] = SIZES[file];
  let W = maxW, H = maxW * h / w;
  if (H > maxH) { H = maxH; W = maxH * w / h; }
  fig += 1;
  children.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120 },
    children: [new ImageRun({ type: "png", data: fs.readFileSync(path.join(DOCS, file)),
      transformation: { width: Math.round(W * 96), height: Math.round(H * 96) },
      altText: { title, description: title, name: path.basename(file) } })] }));
  children.push(caption(`Figure ${fig} - ${title}`));
  return fig;
}

const border = { style: BorderStyle.SINGLE, size: 4, color: "A6A6A6" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths, title, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const cell = (t, i, head) => new TableCell({ borders, width: { size: widths[i], type: WidthType.DXA },
    shading: head ? { fill: "DCE6F2", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({ spacing: { after: 0 },
      alignment: (opts.right || []).includes(i) && !head ? AlignmentType.RIGHT : AlignmentType.LEFT,
      children: runs(line).map((r) => r) })) });
  tab += 1;
  children.push(new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: header.map((h, i) => new TableCell({ borders,
      width: { size: widths[i], type: WidthType.DXA }, shading: { fill: "DCE6F2", type: ShadingType.CLEAR, color: "auto" },
      margins: { top: 50, bottom: 50, left: 90, right: 90 },
      children: [new Paragraph({ spacing: { after: 0 }, children: [new TextRun({ text: h, bold: true, size: 20 })] })] })) }),
      ...rows.map((r) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false)) }))] }));
  children.push(caption(`Table ${tab} - ${title}`));
  return tab;
}

// ------------------------------------------------------------------ title page
const titleLine = (t, size, bold = false, after = 160) => new Paragraph({ alignment: AlignmentType.CENTER,
  spacing: { after }, children: [new TextRun({ text: t, size, bold })] });
children.push(new Paragraph({ spacing: { before: 2200 }, children: [] }));
children.push(titleLine("Enterprise Data Architecture", 44, true));
children.push(titleLine("Part IV - End-to-End Solution Integration and Data-Driven / Database Programming", 30, true, 400));
children.push(titleLine("A quote-to-policy workflow application on the optimised ODS, integrated with a self-maintaining", 24));
children.push(titleLine("machine-learning pipeline over the hybrid data lake", 24, false, 900));
children.push(titleLine("Database Systems (CSCI-GA.2433-001)", 24));
children.push(titleLine("New York University - Courant Institute of Mathematical Sciences", 24, false, 600));
children.push(titleLine("Beckham Joe Roshan Francis Xavier", 26, true));
children.push(titleLine("NetID: bf2568", 24));
children.push(titleLine("Individual submission", 24));
children.push(titleLine("December 18, 2026", 24, false, 400));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Code repository: ", size: 22 }),
  new ExternalHyperlink({ link: GH, children: [new TextRun({ text: GH, style: "Hyperlink", size: 22 })] })] }));
children.push(new Paragraph({ children: [new PageBreak()] }));
children.push(new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 28 })] }));
children.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ------------------------------------------------------------------ 1
H1("1. Introduction and scope");
p("Parts I to III of this project built the separate components of an Enterprise Data Architecture (EDA) for an insurance company that sells Life, Accident & Health (A&H) and Flexible Spending Account (FSA) products. Part I produced the conceptual model. Part II turned it into a PostgreSQL logical schema with four schemas (`ref`, `ods`, `lake` and `analytics`) and designed a zoned data lake. Part III deployed an optimised physical model holding about 2.0 million claims and 600,000 quotes, and it trained five models on real CDC PLACES, BLS and Census data to measure the chronic-disease risk of counties, sales districts and employer groups.");
p("Part IV puts these components together as one working solution. A workflow application now takes a prospect from a quote request to an issued policy, and every price it computes uses a territory factor produced by the machine-learning models. A separate data-driven module watches the data lake. When a new health-indicator release or a new batch of claim notes arrives, the module checks the data, re-trains the models and decides through a governance gate whether the new models may replace the current ones. The two sides never call each other. They meet only in governed tables, so quoting stays fast while the risk picture behind it is renewed with little human intervention.");
p("As the lecture stressed, the data that runs the business must stay separate from the data used to steer it. In this solution the ODS records customers, quotes, applications and contracts. The external data (public health indicators) and the unstructured claim notes live in the lake and the analytics schema, and only group-level results of the models flow back into the operational process. Table 1 maps the steps of the Part IV brief to the sections of this report and to the files in the repository.");
table(["Brief step", "Where it is answered", "Files"], [
  ["1. Select, design and implement business use cases for a data-driven workflow-based application", "Section 2.1 - 2.2", "part4/eda_app/workflow.py, sql/20_part4_workflow.sql"],
  ["2. Document use cases, processes and the application design in a modelling notation", "Sections 2.2 - 2.5 (UML use cases, BPMN, layered design)", "docs/diagrams/*.dot, docs/figures/*.png"],
  ["3. Data-driven module: pipeline for unstructured data, seamless re-training", "Section 3", "part4/datadriven/ (lake, training, pipeline, scheduler), tools/"],
  ["4. End-to-end workflow application with a database connectivity framework (ORM for extra credit)", "Section 4", "part4/eda_app/ (db, models, workflow, web, templates)"],
  ["5. Documentation, screenshots, query optimisation, ORM optimisation", "Section 5", "tests/screenshots.py, tests/benchmark_part4.py, docs/"],
  ["6. Final reference architecture and data governance", "Section 6", "docs/figures/refarch.png"],
], [3300, 2600, 3460], "Brief steps, report sections and repository files");
p(`All software from Parts I to IV is in the GitHub repository ${GH} (folders part1 to part4). The script part4/setup_db.sh rebuilds the complete database from the Part III scripts and the Part IV migration and then trains the first champion models, so every result in this report can be reproduced. The results shown here were produced on PostgreSQL 16 with Python 3.13, SQLAlchemy 2.0, Flask 3.1 and scikit-learn 1.9.`);

// ------------------------------------------------------------------ 2
H1("2. Business use cases, processes and application design");
H2("2.1 The business at a conceptual level");
p("The lecture argued that a team which cannot draw its business in a diagram does not yet understand it. Figure 1 therefore shows the business before any technology: who takes part, what processes they run and where the work happens. Prospects reach the company through the web portal, through a sales associate who visits them in a sales district, or through their employer's HR department for group business. The quote-to-policy process serves all three channels. Underwriters handle the cases the rules cannot decide, actuaries own the territory factors that adjust prices, and the data steward looks after the intake of external data. Public publishers such as the CDC sit outside the business, but their releases change the company's view of risk.");
image("figures/business_conceptual.png", "Conceptual business view: who, what and where", 6.5);
H2("2.2 Business use cases");
p("The use cases from the Part III use-case model were kept, because they already describe a complete workflow, and in Part IV each of them was implemented. Following the lecture, a use case is the unit of scope: UC-3 Rate the quote, for instance, involves several functions (base-rate lookup, factor lookup, rounding) but is one unit of business value. Table 2 lists the use cases with the actor that triggers each one, the code that implements it and the data it reads and writes. The last column shows where an insight from the models enters the operational process.");
table(["Use case", "Actor", "Implemented in", "Reads / writes", "Data-driven input"], [
  ["UC-1 Request quote", "Prospect, agent, employer", "workflow.request_quote, /quote/new, /api/quote", "W quote", "-"],
  ["UC-2 Capture applicant", "(included in UC-1)", "workflow.find_or_create_party", "R/W party, address, party_address; R zip_county", "-"],
  ["UC-3 Rate quote", "Rating service", "workflow.price_lines", "R product_rate, rating_factor; W quote_line", "Approved territory factor (M1)"],
  ["UC-4 Present / accept offer", "Prospect", "workflow.respond_to_offer", "W quote.status", "-"],
  ["UC-5 Submit application", "Prospect / agent", "workflow.submit_application", "W application", "-"],
  ["UC-6 Automated underwriting", "Rules engine", "workflow.evaluate_rules", "R uw_rule, county_risk_score; W application", "County tier (M2), anomaly z (M4)"],
  ["UC-6a Manual underwriting", "Underwriter", "workflow.underwriter_decision, /underwriting", "W application", "Risk card shown to the underwriter"],
  ["UC-7 Issue policy", "System", "workflow.issue_policy", "W contract, contract_benefit, party_role, benefit_agent", "Model version copied to the contract event"],
  ["UC-8 Billing", "Billing service", "workflow.issue_policy", "W contract.billing_method, workflow_event", "-"],
  ["UC-9 Policy document", "Document service", "workflow.issue_policy", "W lake.document, contract_document", "-"],
], [1700, 1350, 2150, 2380, 1780], "Business use cases of the quote-to-policy application");

H2("2.3 Process, workflow and business rules");
p("The lecture separated three ideas that are easy to mix up. A process states what must happen and who is involved; a workflow is the way one organisation chooses to run that process; a business rule is a condition that the process must respect, such as the duty of a bank to report any cash withdrawal above $10,000 to the IRS. The solution keeps the three apart. The process is the BPMN model in Figure 2. The workflow is the code in `eda_app/workflow.py`, where each activity is one function that runs inside one database transaction and writes one row to `ods.workflow_event`. The rules are rows of the table `ods.uw_rule` (Table 3), which the rules engine reads at run time. The business can change a threshold, deactivate a rule or add a rule without a software release.");
image("figures/bpmn_part4.png", "BPMN 2.0 process from quote request to policy in force, with the governed data it reads", 6.5);
p("Figure 2 uses three swim lanes for the prospect, the workflow engine and the underwriter. The exclusive gateway after UC-6 has three outcomes: AUTO_APPROVE continues straight to policy issue, REFER sends the case to the underwriter's queue, and DECLINE ends the case. A quote that is not accepted within 30 days expires. The dashed arrows show the only points where the process touches the output of the models. Both are reads of tables that the data-driven module maintains on its own schedule.");
table(["Rule", "Applies to", "Condition", "Outcome", "Source of the data"], [
  ["R01_MIN_AGE", "All products", "Applicant younger than 18", "DECLINE", "party.date_of_birth"],
  ["R02_MAX_AGE", "All products", "Applicant older than 64", "REFER", "party.date_of_birth"],
  ["R03_MAX_COVERAGE", "All products", "Any line above $150,000", "REFER", "quote_line"],
  ["R04_ACCUMULATION", "All products", "Issued plus new coverage of the party above $250,000", "REFER", "application, quote, quote_line"],
  ["R05_DISCLOSED_DIAB", "AH02R1 diabetes rider", "Applicant discloses diabetes", "REFER", "application.disclosed_conditions"],
  ["R06_DISCLOSED_ANY", "AH02 critical illness", "Any chronic condition disclosed", "REFER", "application.disclosed_conditions"],
  ["R07_COUNTY_ANOMALY", "All products", "County residual |z| >= 2.5 (M4)", "REFER", "analytics.county_risk_score"],
  ["R08_HIGH_TIER_CI", "AH02 critical illness", "County in HIGH chronic-burden tier (M2)", "REFER", "analytics.county_risk_score"],
], [1800, 1600, 2700, 1000, 2260], "Underwriting rules stored in ods.uw_rule");
p("Rules R07 and R08 follow the decisions made in Part III. The M4 anomalies mark counties whose diabetes prevalence the model cannot explain, often for reasons tied to protected attributes, so they are sent to a person rather than priced automatically. M2 was found to be less well calibrated across demographic groups, so it may only trigger a review; it never changes a price.");

H2("2.4 Design of the data-driven workflow-based application");
p("The central design decision is the way the operational side and the analytical side are joined. A synchronous design would call the models while a quote is being rated. This was rejected, because quoting would then depend on the availability and speed of the training code, and because a price must be reproducible long after the model that produced it has been replaced. The solution therefore integrates the two sides asynchronously, as the lecture suggested for the insurance example. The data-driven module writes approved, effective-dated factors to `analytics.rating_factor` and county scores to `analytics.county_risk_score`; the workflow reads them by primary key when it needs them. Each quote line keeps a copy of the factor it used and each quote keeps the identifier of the model version, so a premium can be explained even after several re-training cycles.");
p("Figure 3 places the solution in the layered pattern that the lecture drew on the board. The application layer holds the Flask views, the workflow code and the data-driven module. The application infrastructure layer provides the WSGI server, the SQLAlchemy ORM with its connection pool and the scikit-learn runtime. The storage layer is PostgreSQL together with the lake folders, which map one-to-one to the ADLS Gen2 containers used on Azure in Part III. Management, monitoring and build sit beside the stack.");
image("figures/layers.png", "Layered system architecture of the Part IV solution", 6.5);
p("The Part IV migration `sql/20_part4_workflow.sql` adds the objects that the workflow and the module need on top of the Part III physical model (Table 4). The Part III tables, keys, partitions and indexes are unchanged, so the earlier test views and benchmarks still run.");
table(["Object", "Purpose"], [
  ["ods.product_rate", "Rate book: monthly rate per $1,000 by product and age band. The models never replace it; they only scale it."],
  ["ods.uw_rule", "Business rules of UC-6 (Table 3), evaluated in priority order."],
  ["ods.workflow_event", "Audit trail: one row per activity, with actor, state change, model version and JSON details."],
  ["application.disclosed_conditions, tobacco_use, rules_fired; quote.rating_factor_effective", "Data captured by UC-5 and UC-6; denormalised factor date on the quote."],
  ["analytics.pipeline_run", "One row per pipeline run: trigger, status, dataset version, candidate and champion, gate result, log."],
  ["model_version.champion, promoted_at + partial unique index", "At most one champion per model name, enforced by the database."],
  ["analytics.v_current_rating_factor", "Latest approved factor per product and district."],
  ["analytics.mv_quote_funnel", "Denormalised read model for the dashboard (Section 5.3)."],
  ["analytics.mv_county_features (redefined)", "Now picks the newest dataset version per measure, so a new release replaces the old values in the features."],
  ["Sequences party_id_seq, quote_id_seq, contract_no_seq", "Identifier generation for OLTP inserts."],
], [3600, 5760], "Part IV additions to the physical model");

// ------------------------------------------------------------------ 3
H1("3. Data-driven program module");
H2("3.1 Sources and pipeline");
p("The module (`part4/datadriven`) handles two feeds. The first is the county health-indicator release in the column layout of the CDC PLACES file, one row per county and one column per measure. These releases are semi-structured files that arrive about once a year, and a new release changes the inputs of M1, M2 and M3. The second feed is free-text claim notes in JSON lines, which are unstructured and classified as PHI. New notes are tagged by the M5 tagger, and once enough labelled notes have accumulated the tagger itself is re-trained. Figure 4 shows the cycle for both feeds.");
image("figures/pipeline_part4.png", "Pipeline of the data-driven module for releases (top) and claim notes (bottom)", 6.5);
p("Each file is fingerprinted with SHA-256 and registered in `lake.dataset_version`. A file whose hash is already known is ignored, so the scan can run any number of times without loading the same data twice. The RAW file is never modified. The curated rows are loaded into `analytics.geo_indicator` under a new version identifier, `lake.lineage` records the link from the raw to the curated version, and the feature view is refreshed with `REFRESH MATERIALIZED VIEW CONCURRENTLY`, which does not block readers. The watcher in `datadriven/scheduler.py` runs the scan at a fixed interval, either as its own process or as a thread inside the web application. On Azure the same function would be bound to an Event Grid BlobCreated trigger on the RAW container, which removes the polling delay.");
H2("3.2 Data-quality rules");
p("Before any data can reach a model it must pass the rules in Table 5. The results are stored in `lake.dq_result`. A release that fails a rule is quarantined: it stays registered and visible, but it is not curated and the models do not change.");
table(["Feed", "Rule", "Threshold"], [
  ["PLACES release", "required_measures_present", "All 12 measures used by the models exist as columns"],
  ["PLACES release", "row_count_min_2500", "At least 2,500 county rows"],
  ["PLACES release", "fips_known_pct_ge_99", "At least 99% of FIPS codes exist in ref.county"],
  ["PLACES release", "fips_unique", "No duplicate county"],
  ["PLACES release", "completeness_pct_ge_95", "Every measure at least 95% non-null"],
  ["PLACES release", "prevalence_in_0_100", "All prevalence values between 0 and 100"],
  ["Claim notes", "notes_not_empty / note_text_present_pct_ge_99", "Batch not empty; text present in 99% of notes"],
  ["Claim notes", "no_raw_ssn_pattern", "No text matching a social security number (leakage check)"],
], [1700, 3300, 4360], "Data-quality rules applied before curation");

H2("3.3 Re-training and the champion/challenger gate");
p("Re-training re-uses the Part III design (`datadriven/training.py`). M1 compares linear regression, ridge regression and gradient boosting for county diabetes prevalence; M2 compares logistic regression and an RBF support vector machine for the high chronic-burden class; M3 re-fits the four K-means segments; M4 is derived from the M1 residuals. All scores come from 5-fold cross-validation grouped by state, because a random split lets neighbouring counties appear on both sides and inflates the result. The best algorithm is chosen again on every run, so the algorithm can change when the data changes. This happened in the third run, where logistic regression overtook the SVM for M2.");
p("A new model does not reach the price automatically. It must first pass the gate of governance policy AG-1 (Table 6). Performance and fairness are hard conditions. Stability decides only who approves: a candidate that moves no district factor by more than 5% is promoted by the pipeline, while a larger move is held until an actuary approves it in the application. This keeps people in charge of the decisions that matter and leaves the routine ones to the system, which is the meaning of minimal human intervention in this design.");
table(["Check", "Rule", "Effect if it fails"], [
  ["M1 performance", "Candidate CV R2 >= 0.80 and >= champion R2 on the new data - 0.02", "Candidate rejected"],
  ["M2 performance", "Candidate CV ROC AUC >= 0.90", "Candidate rejected"],
  ["Fairness", "Mean M1 error within +/-0.75 pp in every audit group (urbanicity quartiles; minority-share quartiles when the CONFIDENTIAL Census asset is present)", "Candidate rejected"],
  ["Stability", "No district factor moves by more than 5%", "Candidate held for actuarial approval"],
  ["M5 (notes)", "Candidate micro-F1 >= champion micro-F1 on the same hold-out - 0.005, after at least 2,000 new labelled notes", "Candidate retired"],
], [1700, 5160, 2500], "Gate of governance policy AG-1");
p("On promotion the module writes 423 factors (141 sales districts for the three A&H plans) with today's effective date and approved = true, writes 2 x 3,143 county score rows, renews the employer-group risk profiles and refreshes the dashboard view. The old champion becomes RETIRED but stays in the registry, so earlier quotes still point to an existing model. A held candidate's factors are written with approved = false and a proposed effective date of the first day of next month; the quote process ignores them until an actuary approves the model.");
H2("3.4 Pipeline runs in the demonstration");
p("A new real PLACES release was not available at the time of writing, so `tools/simulate_release.py` derives releases from the real 2025 values by applying documented drift scenarios. The output uses the PLACES column names, so a genuine release can be dropped into the same folder without any code change. The claim notes are synthetic for privacy reasons, as in Part III; `tools/simulate_notes.py` uses the Part III generator, including shared phrases and negations. Table 7 shows the five runs of the end-to-end demonstration.");
table(["Run", "Trigger and data", "Result"], [
  ["1", "Bootstrap from the Part III data (dataset version 103)", "M1 ridge R2 0.870, M2 SVM AUC 0.954 (the Part III values); champions approved with the Part III review; 423 factors effective 2026-01-01"],
  ["2", "Mild release (2026): national drift, noise 0.15 pp", "6/6 quality rules passed; 38,428 rows curated; R2 0.868, AUC 0.954; fairness worst group 0.11 pp; largest factor move 0.7%; promoted automatically"],
  ["3", "3,000 new claim notes", "3,000 PHI documents stored and 2,410 tags written by M5 v1.0.0; M5 re-trained on 52,765 notes, micro-F1 0.944 vs 0.945 for the champion on the same hold-out; within tolerance, promoted"],
  ["4", "Corrupt release (column CHECKUP missing, 1,800 rows)", "Rejected at the quality stage (required_measures_present); nothing curated; champions unchanged"],
  ["5", "Regional shift (2027): South-West and Appalachian states worsen", "Quality and performance passed (R2 0.877, AUC 0.950, LR selected); 3 districts moved by more than 5% (max 5.3%); held; an actuary approved it in the application"],
], [600, 3200, 5560], "Pipeline runs of the demonstration");
p("One limitation of the gate needs to be stated. The champion's score on a new release is an out-of-time score, but here the simulated release is derived from the champion's own training data, so this score is optimistic (0.877 against 0.868 for the cross-validated candidate in run 2). The tolerance of 0.02 absorbs the difference. With real yearly releases the comparison would be fairer, and the tolerance should be reviewed after the first real cycle.");

// ------------------------------------------------------------------ 4
H1("4. End-to-end application and database connectivity");
H2("4.1 Object-relational mapping");
p("The application uses SQLAlchemy 2.0 as its object-relational mapping (ORM) framework, which plays the role that Hibernate plays in Java. The mapping is database-first: the schema is owned by the Part III and Part IV SQL scripts, and `eda_app/models.py` maps 28 classes onto existing tables without ever issuing DDL. Composite primary keys (for example `quote` on (quote_id, requested_at), needed for partitioning in Part III) are mapped as composite identities, and composite foreign keys use `ForeignKeyConstraint`. The partitioned tables `ods.quote` and `ods.quote_line` are mapped like ordinary tables; PostgreSQL routes each insert to the right quarterly partition. Relationships such as `Quote.lines`, `Contract.benefits` and `Application.quote` let the workflow code work with objects (a quote and its lines are saved together through the cascade) rather than with SQL strings embedded in the code.");
p("A session corresponds to one unit of work, and `session_scope()` wraps it in one database transaction. Every use case therefore commits or rolls back as a whole. If policy issue fails half way, for instance, no contract exists without its benefits and roles. The engine keeps a pool of connections for the web tier and checks them before use, which matters when the database is a managed Azure server. The same code runs against Azure Database for PostgreSQL by changing environment variables only.");
p("Not every statement goes through the ORM. Set-oriented work in the data-driven module (bulk inserts of scores and factors, `INSERT ... SELECT` for account profiles, JSON-to-recordset loads of claim notes, view refreshes) uses SQLAlchemy Core with explicit SQL, because the database does this work much faster than object-by-object processing. The factor lookup in UC-3 is also explicit SQL, so that its plan can be checked against the primary key (Section 5.3).");
H2("4.2 User interface and REST channel");
p("The web interface (Flask with Jinja templates) gives each actor a page: a quote form for the prospect or agent, a quote page with the offer, the health questions and the case timeline, an underwriting queue, a policy page with the document from the lake, and an insights page for the actuary and the data steward. The insights page shows the model registry, the pipeline runs with their gate results, the factors in force with their latest change, the data-quality results and the claim-note tags. It also has a button that runs the lake scan on demand and an approval form for held candidates. A JSON endpoint `/api/quote` lets partner channels request quotes with the same workflow code; Section 5.2 shows a response.");

// ------------------------------------------------------------------ 5
H1("5. Documentation of the working solution");
H2("5.1 How the solution meets the requirements");
table(["Requirement of the brief", "How it is met", "Evidence"], [
  ["Data-driven workflow-based database application", "Quote-to-policy workflow on the ODS; price and underwriting use model outputs", "Figures 5 - 10"],
  ["Use cases and processes documented in a notation", "UML use cases (Table 2), BPMN (Figure 2), rules (Table 3)", "Section 2"],
  ["Module that leverages the ML models", "M1 factor, M2 tier, M4 anomaly, M5 tags used by the workflow", "Figures 6, 9, 10"],
  ["Pipeline for unstructured data", "Notes and releases detected, checked, stored with lineage and tagged", "Figures 11, 12"],
  ["Seamless re-training on new data", "Watcher, re-training, gate and promotion without manual steps", "Table 7, Figures 11 - 16"],
  ["Database connectivity framework (ORM)", "SQLAlchemy 2.0 mapping of 28 classes, unit-of-work transactions", "Section 4.1, Table 10"],
  ["End-to-end with minimal human intervention", "Only the gate's exceptions and referred cases need a person", "Figures 15 - 17"],
  ["Query optimisation and denormalisation", "Index-supported lookups, factor snapshot, materialised funnel", "Table 9"],
  ["Reference architecture and governance", "Principles, framework, methods, governance", "Section 6"],
], [3000, 4100, 2260], "Requirements and evidence");

H2("5.2 End-to-end walkthrough");
p("The screenshots were taken by `tests/screenshots.py`, which drives the running application in a headless browser and plays each role in turn. Between steps it drops new data into the lake and presses the scan button, so the screenshots record one continuous run of the solution. The prospect Dana Rivera (aged 38, Harris County, Texas) first requests a $50,000 accident indemnity quote (AH01) on the web channel (Figure 5).");
image("screenshots/02_quote_form.png", "UC-1: quote request form (county picker fills the ZIP code)", 6.0);
p("UC-2 creates the party from a tokenised tax identifier and finds the county from the ZIP code, and UC-3 rates the line. The base monthly rate of $19.13 is multiplied by the approved factor 1.0365 of TX district 3, which gives $19.83 (Figure 6). The page shows the model and the approval behind the factor together with the county risk card.");
image("screenshots/03_quote_offered.png", "UC-3 and UC-4: priced offer with the territory factor and the county risk card", 6.0);
p("Dana accepts the offer and answers the health questions without disclosing a condition. None of the rules in Table 3 applies, so the application is approved automatically and the policy is issued in the same transaction (Figure 7). The policy page lists the benefit, the roles and the policy schedule stored in the lake (Figure 8).");
image("screenshots/04_quote_auto_approved.png", "UC-5 to UC-9: straight-through approval and the case timeline", 6.0, 7.6);
image("screenshots/05_policy_issued.png", "Issued policy P000250001 with its document in the lake", 6.0);
p("The second case comes through the agent channel. Keith Barnes (57) of Greene County, Alabama asks for critical illness cover with the diabetes care rider and discloses diabetes. Greene County is the county with the largest positive anomaly in Part III (z = 5.07) and lies in the HIGH tier, so four rules fire and the case is referred (Figure 9). The underwriter sees the rules and the county risk in the queue, records a note and approves; the policy is then issued (Figure 10). The timeline shows every activity, the actor and the model version involved.");
image("screenshots/07_underwriting_queue.png", "UC-6a: underwriting queue with the rules that fired and the county risk", 6.0);
image("screenshots/08_quote_after_underwriter.png", "Referred case after the underwriter's approval, with the full case timeline", 6.0, 8.0);
p("Next, 3,000 claim notes and the mild 2026 release land in the lake. One scan starts two runs (Figure 11). The release passes the quality rules, the models are re-trained and the gate promotes them; the notes are stored, tagged and used to re-train M5, which is also promoted. Figure 12 shows the log and gate result of the release run.");
image("screenshots/09_insights_after_mild_release.png", "Insights page after the mild release and the claim notes", 6.0, 8.0);
image("screenshots/10_run_detail_promoted.png", "Pipeline run 2: log and gate result of an automatic promotion", 6.0);
p("When Dana asks for the same cover again, the quote uses model version 4 and the factor effective today. Her premium changes from $19.83 to $19.85, because the mild release barely moves Texas relative to the national average (Figure 13). Her first quote keeps its original factor and premium, since both were copied onto the quote line.");
image("screenshots/12_requote_after_retrain.png", "New quote for the same prospect priced with the re-trained champion", 6.0);
p("A corrupt file without the CHECKUP column is then dropped into the lake. The run stops at the quality stage and the champions stay in place (Figure 14).");
image("screenshots/13_run_rejected_dq.png", "Pipeline run 4: corrupt release quarantined by the data-quality rules", 6.0);
p("Finally, the 2027 release shifts several South-West and Appalachian states. The candidate passes the performance and fairness checks, but three districts would move by more than 5%, so the gate holds it (Figure 15). An actuary approves it on the insights page, after which the factors become effective and both models become champions (Figure 16). Dana's third quote now costs $20.80, because the factor of TX district 3 rose from 1.0375 to 1.0874 (Figure 17). The JSON endpoint returned quote 600005 for a New York prospect with the same champion: AH03 at a base of $20.40 and a factor of 0.9472, $22.54 in total per month including the spouse rider.");
image("screenshots/14_insights_held_for_actuary.png", "Pipeline run 5: candidate held for actuarial approval", 6.0, 8.2);
image("screenshots/16_insights_after_approval.png", "Insights page after the actuary's approval", 6.0, 8.2);
image("screenshots/17_requote_after_approval.png", "Third quote for the same prospect after the approved regional update", 6.0);

H2("5.3 Query optimisation and denormalisation");
p("Every query that the workflow sends at a step of the process was checked with `EXPLAIN (ANALYZE, BUFFERS)` (`tests/benchmark_part4.py`, median of seven warm runs). Table 9 shows that the per-quote queries all use an index and read between 2 and 39 blocks. The Part III indexes cover most of them: the hash index on the tax token serves UC-2, and the partial index on REFER, created in Part III for exactly this queue, serves the underwriting page. The factor lookup uses the primary key (product_code, territory_id, effective_date) with a backward scan and LIMIT 1, so finding the factor in force costs three blocks however many historical factors the table accumulates. The accumulation rule probes the prospect index of each quarterly quote partition; this is the cost of the Part III partitioning that was already observed for W4 there, and at 0.09 ms it is acceptable.");
table(["Query", "Access path", "Median (ms)", "Blocks"], [
  ["W1 applicant by tax token (UC-2)", "Hash index ix_party_token_hash", "0.004", "2"],
  ["W6b factor in force (UC-3)", "PK backward index scan, LIMIT 1", "0.006", "3"],
  ["W6c county risk of champions (UC-6)", "PK of county_risk_score", "0.025", "10"],
  ["W9 referral queue, newest 25 (UC-6a)", "Partial index ix_application_open", "0.009", "5"],
  ["W10 case timeline", "ix_wf_case (case_type, case_id, occurred_at)", "0.005", "2"],
  ["W11 accumulation check (rule R04)", "Prospect index per quote partition", "0.088", "39"],
  ["W12 dashboard funnel from mv_quote_funnel", "Scan of a 300-row materialised view", "0.052", "8"],
  ["W12b same funnel on base tables", "Scan of 600,000 quotes + join", "124.0", "8,871"],
], [3300, 3460, 1300, 1300], "Workflow queries after optimisation (EXPLAIN ANALYZE, median of 7)", { right: [2, 3] });
p("Two forms of denormalisation were used on purpose. The first is the factor snapshot. Each quote line stores the factor it was priced with and each quote stores the model version and the factor's effective date. A normalised design would join to `rating_factor` at read time, but it would then show the wrong price once a new factor exists, so here the copy is a requirement for correctness and audit, not only for speed. The second is the dashboard read model `mv_quote_funnel`. Computing the funnel by risk tier from the base tables reads 8,871 blocks and takes 124 ms, while the materialised view answers in 0.05 ms. The view is refreshed concurrently by the pipeline after each promotion, which is the moment the tiers change.");
H2("5.4 Optimisations in the ORM layer");
p("An ORM makes it easy to write code that sends far more statements than needed. The best-known case is the N+1 problem: the underwriting page lists 25 applications, and for each one it shows the quote, the prospect, the county and the products of the quote lines. With the default lazy loading SQLAlchemy sent 97 statements for one page. The page now declares its loading strategy: `joinedload` for the many-to-one relationships, so they arrive in the same join as the applications, and `selectinload` for the one-to-many quote lines, so all lines arrive in one `IN` query. This reduced the page to 2 statements and from 30.9 ms to 3.9 ms (Table 10). Relationships that are always needed, such as County.state and QuoteLine.product, are declared with `lazy=\"joined\"` in the mapping itself.");
table(["ORM technique", "Statements", "Time (ms)"], [
  ["Underwriting page, lazy loading (N+1)", "97", "30.9"],
  ["Underwriting page, joinedload + selectinload", "2", "3.9"],
  ["2,000 audit events, add() and flush per row", "2,000", "474.2"],
  ["2,000 audit events, bulk insert (insertmanyvalues)", "2", "26.6"],
], [5560, 1900, 1900], "Effect of the ORM loading and batching strategies", { right: [1, 2] });
p("Writes were treated the same way. Flushing objects one at a time sends one INSERT per row, while SQLAlchemy 2.0's bulk insert groups the rows into multi-row statements; for 2,000 workflow events this is 18 times faster. Within a use case the session flushes only when a generated key is needed (the party identifier before its address, the application identifier before its event), and the rest is sent together at commit. `expire_on_commit=False` avoids reloading objects that the page renders after the transaction has ended. Finally, the engine's connection pool means that a request does not pay for a new database connection.");

// ------------------------------------------------------------------ 6
H1("6. Final reference architecture");
p("A reference architecture consists of foundational principles, an organising framework, a consistent method to plan, deliver and operate solutions, and an overarching governance. Figure 18 shows the final version for this project. It refines the Part III architecture in two ways: the business domain is now explicit (processes, rules and capabilities rather than only data), and the integration between the domains is the governed-table pattern that Part IV implemented.");
image("figures/refarch.png", "Final reference architecture across the business, application, DIKW and infrastructure domains", 6.5);
H2("6.1 Foundational principles");
p("Six principles guide every design decision in the solution. They play the same role as the short statement of values that a large company places at its entrance: every business unit is expected to follow them.");
table(["Principle", "Statement", "Where it shows in Part IV"], [
  ["P1 One governed copy", "Each fact has one owner and one authoritative copy in the ODS", "Parties are found by token before a new one is created; the lake links to ODS keys"],
  ["P2 Separation of operational and analytical data", "Analytics never writes to OLTP tables; OLTP reads analytics only through governed tables", "Pipeline writes rating_factor and county_risk_score only"],
  ["P3 Traceability", "Every price and decision can be traced to a model, dataset version and person", "Factor snapshot on quote lines; workflow_event; pipeline_run; lineage"],
  ["P4 Group-level insight", "No individual health scoring from external data", "Models score counties, districts and employers; disclosed conditions only refer cases"],
  ["P5 Automate the routine, escalate the exceptions", "Machines handle the standard path; people decide the unusual or high-impact cases", "Auto-approval vs referral; gate promotion vs actuarial approval"],
  ["P6 Protect by classification", "Controls follow the PUBLIC / CONFIDENTIAL / PHI class of the data", "Claim notes stored as PHI; tokenised tax IDs; role grants"],
], [2100, 3400, 3860], "Foundational principles of the reference architecture");
H2("6.2 Organising framework");
p("The framework follows the four domains that TOGAF uses, with the information domain viewed through the DIKW pyramid. The business domain holds the capabilities (product, sales, underwriting, risk management), the processes of Section 2 and the rules. The application domain holds the workflow application and the data-driven module, which communicate only through governed tables. In the DIKW domain, data are the raw releases, ODS records and claim notes; information is the curated indicators, the feature view and the note tags; knowledge is the risk scores, segments and anomalies; and wisdom is the approved factors and underwriting decisions that act on that knowledge. The infrastructure domain holds PostgreSQL (Azure Flexible Server), the lake (ADLS Gen2) and the compute for the application and the watcher.");
H2("6.3 Methods to plan, deliver and operate");
p("The project itself followed a roadmap of four increments: the conceptual model, then the logical schema and the lake, then the physical design and the models, and finally the integrated solution. Each increment was delivered and reviewed before the next one began, so later parts could build on tested earlier work. Delivery uses the repository and `setup_db.sh`, which rebuilds the database and the first models from scripts, so an environment can be recreated at any time. Operation is largely automatic. The watcher runs the pipeline, the gate decides routine promotions, and the registry, the run log and the workflow log let the operators see what happened and why. The Part III Azure scripts provision the same components in the cloud.");
H2("6.4 Governance");
p("Governance is the set of processes and structures that keep the solution in line with the principles. Table 12 lists the aspects named in the brief and how the solution addresses each one.");
table(["Governance aspect", "Measures in the solution"], [
  ["Metadata management", "lake.data_source, data_asset and dataset_version describe every file with owner, zone, form, classification and hash; health_measure documents every indicator"],
  ["Data quality", "Rules in Table 5 run before curation; results kept in lake.dq_result; failing releases quarantined (run 4); database constraints and rule-checked inputs in the workflow"],
  ["Data lifecycle", "RAW files immutable and versioned; curated versions linked by lineage; retain_until on documents (10 years for notes and policies); quote partitions detached by quarter (Part III)"],
  ["Preventing data loss", "Each use case is one transaction; write-ahead log and zone-redundant backups on Azure; retired models and old factors are kept, never overwritten"],
  ["Preventing data leakage", "Tax IDs tokenised before storage; notes classified PHI and checked for SSN patterns; separate database roles for analysts, stewards and the application (Part II); TLS to the managed server"],
  ["Bias in socio-technical systems", "Protected attributes never used as features; fairness check by urbanicity quartile in every run, and by minority share when the CONFIDENTIAL Census asset is present; M2 limited to triage"],
  ["Limiting decision power", "Models never decline an applicant; they can only refer a case to a person or scale a price within 0.85 - 1.20 with a credibility weight of 0.5; moves above 5% need an actuary"],
  ["Accountability and transparency", "Model registry with approver and date; gate results stored per run; every quote shows the model and the factor behind its price; workflow_event shows every activity and actor"],
], [2500, 6860], "Data and model governance in the solution");
p("The fairness check deserves one comment. The CONFIDENTIAL minority-share asset from Part III is stored in the cleaned zone of the Azure lake and is not part of the public repository. When it is absent, the gate checks the calibration of M1 across urbanicity quartiles only, which in the demonstration stayed within 0.15 percentage points. The code reads the Census asset automatically when it is present, and in production the gate should run with both groupings.");

// ------------------------------------------------------------------ 7
H1("7. Conclusion and limitations");
p("Part IV turned the separate results of Parts I to III into one solution that runs from a prospect's first request to an issued policy and keeps its own risk models current. In the demonstration, three new data drops produced five pipeline runs: two automatic promotions, one rejected release and one candidate that an actuary approved. Each change reached the quote process without code changes or restarts, and each price remained traceable to the model that produced it. The ORM made the workflow code readable, and the measurements show that its overhead stays low when the loading strategy is chosen with care.");
p("The limitations are the following. The new releases are simulated from the real 2025 data, so the out-of-time comparison in the gate is optimistic; the claim notes are synthetic, so the M5 metrics are an upper bound; the human approvals were performed by the author in the roles of underwriter and actuary; and the demonstration ran on a local PostgreSQL 16 instance with the same settings as the Azure server rather than on the Azure deployment itself. The pricing formula is deliberately simple, a rate book scaled by a territory factor, and a real insurer would add the full set of rating variables that its actuaries approve.");

// ------------------------------------------------------------------ appendix
H1("Appendix A - Repository and how to run the solution");
table(["Path", "Content"], [
  ["part1/", "Part I report, ER diagram, DBML model"],
  ["part2/", "Part II report, logical schema SQL, lake design and catalogue"],
  ["part3/", "Part III report, physical design SQL, benchmark, ML code and models, curated lake data, Azure scripts"],
  ["part4/sql/20_part4_workflow.sql", "Part IV migration (Table 4)"],
  ["part4/eda_app/", "db.py (engine, sessions), models.py (ORM), workflow.py (process and rules), web.py and templates (UI, REST)"],
  ["part4/datadriven/", "lake.py (detection, quality, curation), training.py, pipeline.py (cycle, gate, approval), scheduler.py (watcher)"],
  ["part4/tools/", "simulate_release.py, simulate_notes.py"],
  ["part4/tests/", "smoke.py, screenshots.py (end-to-end demonstration), benchmark_part4.py"],
  ["part4/docs/", "Figures, diagram sources, screenshots, benchmark_part4.csv, e2e_log.json"],
  ["part4/setup_db.sh", "Rebuilds the database from the Part III scripts and the Part IV migration and bootstraps the models"],
], [3000, 6360], "Repository layout");
p("To run the solution: install PostgreSQL 16 and the packages in part4/requirements.txt, run `./setup_db.sh` in part4 (about four minutes), start the application with `python3 -m eda_app.web` and open http://localhost:5000. Setting `EDA_SCHEDULER=1` starts the lake watcher inside the application; alternatively `python3 -m datadriven.scheduler --interval 60` runs it as its own process. New data is added with the two tools in part4/tools.");

// ------------------------------------------------------------------ document
const doc = new Document({
  creator: "Beckham Joe Roshan Francis Xavier", title: "EDA Project Part IV - bf2568",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3864" }, paragraph: { spacing: { before: 320, after: 140 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 25, bold: true, color: "2F5597" }, paragraph: { spacing: { before: 220, after: 100 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "b", levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2022", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] }] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: "bf2568 - EDA Part IV - page ", size: 18 }), new TextRun({ children: [PageNumber.CURRENT], size: 18 })] })] }) },
    children,
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(process.argv[2], b); console.log("ok", fig, "figures", tab, "tables"); });
