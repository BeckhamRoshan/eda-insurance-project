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
const LIVE = "https://eda-insurance-project.vercel.app/";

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

const H3 = (t) => children.push(new Paragraph({ keepNext: true, spacing: { before: 160, after: 80 }, children: [new TextRun({ text: t, bold: true, italics: true })] }));

// ------------------------------------------------------------------ title page
const titleLine = (t, size, bold = false, after = 160) => new Paragraph({ alignment: AlignmentType.CENTER,
  spacing: { after }, children: [new TextRun({ text: t, size, bold })] });
children.push(new Paragraph({ spacing: { before: 2200 }, children: [] }));
children.push(titleLine("Enterprise Data Architecture", 44, true));
children.push(titleLine("Part IV", 30, true, 400));
children.push(titleLine("A ‘quote to policy’ application utilises an optimised ODS and is linked to an automated machine learning pipeline which analyses data in a hybrid data lake.", 24, false, 900));
children.push(titleLine("Database Systems (CSCI-GA.2433-001)", 24));
children.push(titleLine("New York University – Courant Institute of Mathematical Sciences", 24, false, 600));
children.push(titleLine("Beckham Joe Roshan Francis Xavier", 26, true));
children.push(titleLine("NetID: bf2568", 24));
children.push(titleLine("Individual", 24));
children.push(titleLine("December 18th 2026", 24, false, 400));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Code repository: ", size: 22 }),
  new ExternalHyperlink({ link: GH, children: [new TextRun({ text: GH, style: "Hyperlink", size: 22 })] })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: "Hosted demo: ", size: 22 }),
  new ExternalHyperlink({ link: LIVE, children: [new TextRun({ text: LIVE, style: "Hyperlink", size: 22 })] })] }));
children.push(new Paragraph({ children: [new PageBreak()] }));
children.push(new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 28 })] }));
children.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ------------------------------------------------------------------ 1
H1("1. Introduction and scope");
p("Parts I to III developed different elements of an Enterprise Data Architecture (EDA) for an insurance firm which offers Life, Accident & Health (A&H) and Flexible Spending Account (FSA) products. Part I defined a conceptual model and Part II created a PostgreSQL database schema comprising four schemas (`ref`, `ods`, `lake` and `analytics`) and defined a zoned data lake. Part III deployed an optimised version of this database containing around 2.0 million claims and 600,000 quotes and trained five models using real data from the CDC, BLS and Census to analyse the risk of chronic disease for counties, sales regions and employer groups.");
p("Part IV combines all these parts to create a working system. A ‘quote to policy’ application takes potential customers from quote requests to policy creation and all pricing decisions make use of territory factors generated by the models. Separately, a data-driven component monitors the data lake and, when new public health information or batches of claim information become available, checks data and re-trains models. It then decides (using a control gate) whether new models can replace existing ones. Never do the two components communicate with each other – they only interact via controlled tables. Consequently, quoting remains fast and the underlying risk analysis is updated with minimal human involvement.");
p("As emphasised in the lecture, operational and controlling information must remain distinct. For this solution, customers, quotes, applications and policies are recorded in the ODS. External information (public health information) and claim information are stored in the data lake and analytics schema. Only aggregated model outputs are returned to inform the operational process. Table 1 links the steps in the Part IV specification to appropriate sections of this report and files in the code repository.");
table(["Brief step", "Answered in", "Files"], [
  ["1. Define and implement business use cases for a data-driven workflow application", "Sections 2.1-2.2", "part4/eda_app/workflow.py, sql/20_part4_workflow.sql"],
  ["2. Document business use cases, processes and application using modelling techniques", "Sections 2.2-2.4 (use cases, BPMN and design)", "docs/diagrams/*.dot, docs/figures/*.png"],
  ["3. Data-driven application – unstructured data pipeline and re-training", "Section 3", "part4/datadriven/ (lake, training, pipeline, scheduler), tools/"],
  ["4. ‘Quote to policy’ application and database (with optional ORM)", "Section 4", "part4/eda_app/ (db, models, workflow, web, templates)"],
  ["5. Documentation and screenshots, query and ORM optimisations", "Section 5", "tests/screenshots.py, tests/benchmark_part4.py, docs/"],
  ["6. Final architecture and control", "Section 6", "docs/figures/refarch.png"],
], [3300, 2600, 3460], "Brief, report and code information");
p("All code from Parts I to IV is in the GitHub repository referenced above (sub-folders part1 to part4). A script part4/setup_db.sh re-creates the database using both Part III and Part IV code and then trains initial ‘champion’ models. Hence all results presented in this report can be reproduced. As mentioned, results were generated using PostgreSQL 16, Python 3.13, SQLAlchemy 2.0, Flask 3.1 and scikit-learn 1.9.");

// ------------------------------------------------------------------ 2
H1("2. Business and application");
H2("2.1 Business");
p("As discussed in the lecture, those who do not represent their business in some form do not fully understand it. Figure 1 illustrates the business – who is involved, what they do and where. Prospects can approach an insurance firm either via a web portal, or through a sales representative who visits them in specific sales regions, or through their employer’s Human Resources department (for group business). The ‘quote to policy’ process supports all three approaches. Underwriters process those cases which the business rules cannot handle and actuaries own the territory factors used to modify prices. The data custodian manages receipt of external information. Outside the business are public bodies such as the CDC whose information affects how the firm assesses risk.");
image("figures/business_conceptual.png", "Business overview", 6.5);
H2("2.2 Use cases");
p("Use cases from the Part III model were retained since they fully define a business process. In Part IV each use case was realised. As discussed in the lecture, a use case defines a scope – for example, use case UC-3 ‘Rate quote’ comprises a number of functions (look-up base rate and factors and round) but represents one area of business value. Table 2 lists each use case, the actor(s) initiating it, the code implementing it and information that it reads and writes. The final column indicates where model-derived information is fed back into the business process.");
table(["Use case", "Actor", "Implemented", "Read/write", "Data-driven input"], [
  ["UC-1 Request quote", "Prospect, agent, employer", "workflow.request_quote, /quote/new, /api/quote", "W quote", "-"],
  ["UC-2 Capture applicant", "(included in UC-1)", "workflow.find_or_create_party", "R/W party, address, party_address; R zip_county", "-"],
  ["UC-3 Rate quote", "Rating service", "workflow.price_lines", "R product_rate, rating_factor; W quote_line", "Approved territory factor (M1)"],
  ["UC-4 Present/accept offer", "Prospect", "workflow.respond_to_offer", "W quote.status", "-"],
  ["UC-5 Submit application", "Prospect/agent", "workflow.submit_application", "W application", "-"],
  ["UC-6 Automated underwriting", "Rules engine", "workflow.evaluate_rules", "R uw_rule, county_risk_score; W application", "County tier (M2), anomaly z (M4)"],
  ["UC-6a Manual underwriting", "Underwriter", "workflow.underwriter_decision, /underwriting", "W application", "Risk card shown to underwriter"],
  ["UC-7 Issue policy", "System", "workflow.issue_policy", "W contract, contract_benefit, party_role, benefit_agent", "Model version copied to contract event"],
  ["UC-8 Billing", "Billing service", "workflow.issue_policy", "W contract.billing_method, workflow_event", "-"],
  ["UC-9 Policy document", "Document service", "workflow.issue_policy", "W lake.document, contract_document", "-"],
], [1700, 1350, 2150, 2380, 1780], "Quote to policy use cases");

H2("2.3 Process and rules");
p("Three concepts can easily be confused. A process defines what is to be done and by whom. A workflow is how one organisation implements a particular process. Business rules specify constraints that must be observed – for example, banks are required to report cash withdrawals of over $10,000 to the IRS. Here, the three aspects are maintained separately. The process is represented by a BPMN model (Figure 2). Workflow code (in `part4/eda_app/workflow.py`) executes one function per process activity – each function writes one row to `ods.workflow_event`. Business rules are rows in `ods.uw_rule` which are read by the rules engine. Changes can be made to rules (for example, modifying a rule’s condition or de-activating it) and/or new rules added without requiring a software update.");
image("figures/bpmn_part4.png", "‘Quote to policy’ process (and relevant data) – BPMN 2.0", 6.5);
p("After UC-6 there are three options from an exclusive gateway – AUTO_APPROVE goes directly to policy issue, REFER forwards to the underwriter’s queue and DECLINE closes the case. If a quote is not accepted within 30 days it lapses. Again, the only points at which the process interacts with model outputs are indicated by dashed arrows. Both involve reading tables maintained by the data-driven component according to its own schedule.");
table(["Rule", "Applies to", "Condition", "Outcome", "Data source"], [
  ["R01_MIN_AGE", "All products", "Applicant < 18 years", "DECLINE", "party.date_of_birth"],
  ["R02_MAX_AGE", "All products", "Applicant > 64 years", "REFER", "party.date_of_birth"],
  ["R03_MAX_COVERAGE", "All products", "Any quote line > $150k", "REFER", "quote_line"],
  ["R04_ACCUMULATION", "All products", "Issued and new party cover > $250k", "REFER", "application, quote, quote_line"],
  ["R05_DISCLOSED_DIAB", "AH02R1 diabetes rider", "Applicant discloses diabetes", "REFER", "application.disclosed_conditions"],
  ["R06_DISCLOSED_ANY", "AH02 critical illness", "Any chronic condition disclosed", "REFER", "application.disclosed_conditions"],
  ["R07_COUNTY_ANOMALY", "All products", "County residual |z| ≥ 2.5 (M4)", "REFER", "analytics.county_risk_score"],
  ["R08_HIGH_TIER_CI", "AH02 critical illness", "County in HIGH chronic burden tier (M2)", "REFER", "analytics.county_risk_score"],
], [1800, 1600, 2700, 1000, 2260], "Underwriting rules (ods.uw_rule)");
p("Rules R07 and R08 follow those identified in Part III. Counties for which the model cannot explain diabetes prevalence (often due to issues relating to protected characteristics) are sent to a person for handling – they are not automatically priced. M2 was found to be less well calibrated across different population groups and so may only prompt a review. It never alters pricing.");

H2("2.4 Application design");
p("As mentioned, a synchronous approach – invoking models to support quote rating – was rejected since this would make quoting dependent upon both the availability and speed of model training code. Moreover, prices must remain reproducible long after the model used to generate them has been replaced. Instead, the two aspects are asynchronously integrated – as suggested in the lecture for the insurance example. The data-driven component writes approved and dated territory factors to `analytics.rating_factor` and county risk scores to `analytics.county_risk_score`. The workflow then accesses these by primary key as and when required. Furthermore, each quote line stores the factor used to rate it and each quote stores the model version identifier. Thus, even following multiple model re-trainings, premiums can continue to be explained.");
p("As shown in Figure 3, this solution follows the multi-layered architecture illustrated in the lecture. The application layer contains both the web application (Flask) and data-driven components as well as workflow code. Below this is the application support layer which provides a WSGI server, a SQLAlchemy database ORM (with connection pooling) and scikit-learn. Finally, the storage layer comprises PostgreSQL and lake directories which correspond one-for-one with Azure ADLS Gen2 storage containers used in Part III. Control, monitoring and build facilities are located alongside.");
image("figures/layers.png", "Part IV system architecture", 6.5);
p("Additional objects required by both the workflow and data-driven components are added to the Part III physical model (Table 4). The original Part III tables, keys and indexes are unaffected and previous test views and benchmarking continue to operate.");
table(["Object", "Purpose"], [
  ["ods.product_rate", "Monthly rate per $1,000 by product and age range. Never replaced by models – just scaled."],
  ["ods.uw_rule", "Business rules (Table 3) for UC-6. Evaluated in order of priority."],
  ["ods.workflow_event", "One record for each workflow activity. Includes actor, state and model version, together with further details (in JSON format)."],
  ["application.disclosed_conditions, tobacco_use, rules_fired; quote.rating_factor_effective", "Information captured by UC-5 and UC-6. Denormalised factor date attached to quotes."],
  ["analytics.pipeline_run", "One record for each pipeline execution. Details of initiation, status and data set version together with candidate and champion models and gate decision. Also a log."],
  ["model_version.champion, promoted_at plus partial unique index", "At most one ‘champion’ per model name (database-enforced)."],
  ["analytics.v_current_rating_factor", "Most recently approved territory factor per product and region."],
  ["analytics.mv_quote_funnel", "Denormalised read model for use in the dashboard (Section 5.3)."],
  ["analytics.mv_county_features (redefined)", "Now selects the most recent version of each measure’s data – so that new data replaces old values in the feature information."],
  ["party_id_seq, quote_id_seq, contract_no_seq", "To generate identifiers for OLTP data insertions."],
], [3600, 5760], "Part IV model additions");

// ------------------------------------------------------------------ 3
H1("3. Data-driven application");
H2("3.1 Data and pipeline");
p("Two information sources are processed by the data-driven component. First, public health information for counties is provided in the same format as the CDC PLACES file (one row per county and one column per measure). Such information is supplied roughly once per year and a new version affects the inputs to models M1, M2 and M3. Second, free text claim notes are also processed. These unstructured data are designated as PHI and are tagged by the M5 tagger. Once sufficient labelled notes have been gathered the tagger is re-trained. Both pipelines operate as shown in Figure 4.");
image("figures/pipeline_part4.png", "Data-driven pipeline for releases (top) and claim notes (bottom)", 6.5);
p("Each file is given a SHA-256 ‘fingerprint’ and stored in `lake.dataset_version`. Files with existing fingerprints are ignored allowing the scanning process to be executed as often as desired – without loading the same data twice. The RAW file is never altered. Curated data are loaded into `analytics.geo_indicator` associated with a new version number. The relationship between RAW and curated versions is recorded in `lake.lineage`. The feature view is then refreshed using `REFRESH MATERIALIZED VIEW CONCURRENTLY` – which does not prevent users accessing it. The scanning process (in `datadriven/scheduler.py`) runs periodically – either as a dedicated process or as a thread within the web application. On Azure the same function would be linked to an Event Grid BlobCreated event on the RAW storage container to avoid having to poll.");
H2("3.2 Data quality");
p("Prior to using any data to train models, they must conform to the rules in Table 5. Data which fails any rule are quarantined – they remain in the system and are visible but are not curated and do not cause models to change.");
table(["Feed", "Rule", "Threshold"], [
  ["PLACES release", "required_measures_present", "All 12 measures used by models are present as columns"],
  ["PLACES release", "row_count_min_2500", "At least 2,500 county rows"],
  ["PLACES release", "fips_known_pct_ge_99", "At least 99% of FIPS codes exist in ref.county"],
  ["PLACES release", "fips_unique", "No duplicate counties"],
  ["PLACES release", "completeness_pct_ge_95", "All measures have at least 95% non-null values"],
  ["PLACES release", "prevalence_in_0_100", "All prevalence values are between 0 and 100"],
  ["Claim notes", "notes_not_empty / note_text_present_pct_ge_99", "Non-empty batch. Text present in 99% of notes."],
  ["Claim notes", "no_raw_ssn_pattern", "No text matching a social security number (to check for data leakage)."],
], [1700, 3300, 4360], "Pre-curating data quality rules");
H2("3.3 Re-training and gate");
p("As mentioned, re-training follows the same structure as in Part III (`datadriven/training.py`). M1 evaluates linear regression and ridge regression and gradient boosting to analyse county diabetes prevalence. M2 evaluates logistic regression and RBF support vector machine to analyse counties in the high chronic disease burden category. M3 re-fits four K-means clusters. M4 is based on M1 residuals. All scores are obtained using 5-fold cross-validation grouped by state – as noted earlier, a random division may cause adjacent counties to appear on both sides thereby inflating results. Again, the best algorithm is selected for each re-training exercise so that the algorithm may change as data changes. This occurred on the third training (run 5) where logistic regression replaced the SVM for M2.");
p("New models do not automatically affect pricing. Instead they must pass a gate based on governance policy AG-1 (see Table 6) before doing so. Both performance and fairness are stringent requirements. Only stability determines who can approve new models – those which do not alter district factors by more than 5% are automatically promoted by the pipeline. Greater changes are held back and await actuarial approval (within the application) before affecting pricing. As explained, this ensures that key decisions remain with people and routine decisions are handled by the system – embodying the principle of minimal human involvement in this solution.");
table(["Check", "Rule", "Effect of failure"], [
  ["M1 performance", "Candidate CV R2 ≥ 0.80 and ≥ (champion R2 on new data – 0.02)", "Candidate rejected"],
  ["M2 performance", "Candidate CV ROC AUC ≥ 0.90", "Candidate rejected"],
  ["Fairness", "Mean M1 error within ±0.75 pp across all audit groups (urbanity quartiles and minority share quartiles where the CONFIDENTIAL Census asset is available)", "Candidate rejected"],
  ["Stability", "No district factors altered by > 5%", "Candidate held for actuarial approval"],
  ["M5 (notes)", "Candidate micro-F1 ≥ (champion micro-F1 on same hold-out – 0.005) after at least 2,000 new labelled notes", "Candidate retired"],
], [1700, 5160, 2500], "AG-1 gate checks");
p("When promoted, 423 factors (141 sales regions for the three A&H products) are written with today’s date and approved = true. Also 2×3,143 rows of county scores are written. Employer group risk profiles are updated and the dashboard view refreshed. The previous model becomes RETIRED but remains in the database so that earlier quotes continue to refer to a valid model. Factors for a held candidate are written with approved = false and a proposed effective date of the first day of next month. These are ignored by the quote process until actuarially approved.");
H2("3.4 Pipeline in the demo");
p("As mentioned, a new real PLACES information source was not available at the time of writing. Instead, `tools/simulate_release.py` generates simulated PLACES information from actual 2025 data incorporating specified patterns of change. Output adopts the PLACES column names so that real information can be placed in the same directory without modifying any code. Claim notes are also synthetically generated (for data privacy, as in Part III) and `tools/simulate_notes.py` uses the Part III note generation tool – including common expressions and negations. Table 7 gives details of five pipeline executions in the end-to-end example.");
table(["Run", "Trigger and data", "Result"], [
  ["1", "Initialise from Part III data (version 103)", "M1 ridge R2 0.870, M2 SVM AUC 0.954 (as in Part III). Models approved as in Part III. 423 factors effective from 2026-01-01."],
  ["2", "Mild (2026) – national change and 0.15 pp noise", "6 of 6 quality rules satisfied. 38,428 rows curated. R2 0.868, AUC 0.954. Worst group fairness 0.11 pp. Largest factor change 0.7%. Automatically promoted."],
  ["3", "3,000 new claim notes", "3,000 PHI documents stored and 2,410 tags generated by M5 v1.0.0. M5 re-trained on 52,765 notes. Micro-F1 0.944 (vs 0.945 for champion on same hold-out) – within acceptable range. Promoted."],
  ["4", "Corrupt (CHECKUP column absent; 1,800 rows)", "Rejected at quality check (required_measures_present). No data curated. Models unchanged."],
  ["5", "Regional (2027) – South-West and Appalachian states deteriorate", "Quality and performance both passed (R2 0.877, AUC 0.950 – LR selected). 3 districts had factor changes > 5% (maximum 5.3%). Held. Actuary approved in application."],
], [600, 3200, 5560], "Pipeline executions");
H3("Champion score");
p("A new release’s champion score is an out-of-time (‘future’) score – however here the simulated release is based on the champion’s training data and so the score is favourable (0.877 compared to 0.868 for the cross-validated candidate in run 2). A tolerance of 0.02 covers the difference. For real releases comparisons would be more equitable and the tolerance should be re-examined following the first real release cycle.");

// ------------------------------------------------------------------ 4
H1("4. Application and database");
H2("4.1 Mapping");
p("SQLAlchemy 2.0 provides the object-relational mapping (as Hibernate does for Java) and the database defines the schema – Part III and Part IV define the database schema. The 28 classes in `eda_app/models.py` map to these tables without issuing any DDL. Composite primary keys (for example, quote on (quote_id, requested_at) – required for Part III partitioning) are recognised as composite keys and composite foreign keys utilise `ForeignKeyConstraint`. As mentioned above, the partitioned tables `ods.quote` and `ods.quote_line` are mapped like other tables and PostgreSQL directs inserts to the correct quarterly partition. Relationships such as `Quote.lines` and `Contract.benefits` enable the workflow to interact with objects (quotes and their lines are saved together using cascading) rather than SQL code embedded in the workflow code.");
p("A session represents a unit of work and is enclosed by `session_scope()` in a single database transaction. Consequently, all use cases either commit or roll back as a single operation. For example, if policy issue fails part-way through processing then neither will a contract (and associated benefits and roles) be created. An engine maintains a pool of database connections for use by the web layer and verifies these prior to use – particularly important where the database is an Azure-managed server. Identical code is used for both Azure Database for PostgreSQL and a local database simply by altering environment variables.");
H3("Some operations bypass the ORM");
p("Set-based operations in the data-driven component (bulk insertion of scores and factors, `INSERT…SELECT` for account information and JSON to recordset conversion of claim notes, and refreshing views) use SQLAlchemy Core and explicit SQL since the database performs these operations much faster than processing objects. Again using explicit SQL, the factor query in UC-3 allows its query plan to be verified against the primary key of `rating_factor` (Section 5.3).");
H2("4.2 Interface and REST");
p("A web interface (based on Flask and Jinja) provides a dedicated page for each role – a quote request page (for both prospect and agent), a quote with offer, health questions and case information; an underwriting worklist; a policy page containing a policy document from the lake; and an insights page (for both actuary and data-steward). The insights page displays the model registry, pipeline runs and their gate outcomes, active factors and most recent changes to them, data quality outcomes and claim note tags. There is also a button to trigger on-demand scanning of the lake and a form to approve pending candidates. A JSON service at `/api/quote` enables partner services to request quotes using identical workflow code – an example response is shown in Section 5.2.");

// ------------------------------------------------------------------ 5
H1("5. Working solution");
H2("5.1 Satisfying requirements");
table(["Requirement", "How met", "Evidence"], [
  ["Data-driven workflow database application", "Quote-to-policy and pricing/underwriting use model outputs", "Figs 5-10"],
  ["Use cases and processes", "As UML use cases (Table 2) and BPMN (Fig 2) and rules (Table 3)", "Section 2"],
  ["ML model utilisation", "M1, M2, M4 and M5 factors and models used in workflow", "Figs 6, 9 and 10"],
  ["Unstructured data pipeline", "Notes and releases identified, validated and stored with provenance and tags", "Figs 11 and 12"],
  ["Automatic re-training with new data", "Watcher, re-training, gate and promotion – no manual action required", "Table 7 and Figs 11-16"],
  ["Database (ORM)", "28 classes mapped using SQLAlchemy 2.0. Unit of work transactions", "Section 4.1 and Table 10"],
  ["Low human involvement", "Only gate exceptions and referred cases require human intervention", "Figs 15-17"],
  ["Query optimisation and denormalisation", "Indexed queries, factor snapshot and materialised funnel", "Table 9"],
  ["Reference and governance", "Principles, framework, approach and governance", "Section 6"],
], [3000, 4100, 2260], "Requirements and evidence");
H2("5.2 End-to-end");
p("Screenshots were captured by `tests/screenshots.py` which drives the live application and performs all roles in succession. Between some steps fresh data is added to the lake and the scan button is pressed – allowing a complete end-to-end execution to be captured. Prospect Dana Rivera (age 38, Harris County, Texas) initially requests a $50k accident insurance quote (AH01) via the web interface (Fig 5).");
image("screenshots/02_quote_form.png", "UC-1: Quote request (county selects ZIP code)", 6.0);
p("UC-2 creates a party from a tokenised tax ID and identifies a county from a ZIP code. UC-3 then assesses a quote line. The basic monthly rate ($19.13) is multiplied by the authorised TX district 3 factor (1.0365) to give $19.83 (Fig 6). Both the relevant model and authorising factor plus the county risk information are shown.");
image("screenshots/03_quote_offered.png", "UC-3 and UC-4: Priced quote showing territory factor and county risk", 6.0);
p("Dana accepts this quote and responds to health questions – without revealing any medical issues. As none of the rules in Table 3 apply, the application is automatically authorised and policy issued in the same transaction (Fig 7). Policy information including benefits and roles, and policy schedule are listed on the policy page (Fig 8).");
image("screenshots/04_quote_auto_approved.png", "UCs 5-9: Automatic authorisation and case information", 6.0, 7.6);
image("screenshots/05_policy_issued.png", "Policy P000250001 and policy document from lake", 6.0);
p("A second case comes via an agent. Keith Barnes (57) of Greene County, Alabama requests critical illness insurance including a diabetes care add-on and reveals he has diabetes. Greene County has the largest positive anomaly (z=5.07) in Part III and falls in the HIGH tier – so four rules apply and the case is referred (Fig 9). The underwriter sees the relevant rules and county risk information in the underwriting worklist. They add a comment and then authorise the case – policy is then issued (Fig 10). All actions, along with the relevant role and model versions, are shown in the case information.");
image("screenshots/07_underwriting_queue.png", "UC 6a: Underwriting worklist including rules and county risk", 6.0);
image("screenshots/08_quote_after_underwriter.png", "Referred case following underwriter’s authorisation – with case information", 6.0, 8.0);
p(`A simplified version of the solution is also available at ${LIVE} (on a Vercel serverless function with a Neon PostgreSQL database). It executes the same workflow code for 20,350 parties and 15,000 contracts – plus 20,000 quotes – as well as all 245,614 real health information rows. It includes the same pipeline runs as described above and also contains a candidate awaiting actuarial authorisation which may be authorised using the Insights page. However, serverless functions do not provide access to both scikit-learn and a persistent file system – so on this site the lake scan is replaced by a notice and pipeline runs derive from those executed on the data platform (see part4/hosted/VERCEL.md for further details).`);
p("Next, 3,000 claim notes and a light 2026 release are added to the lake. One scan triggers two pipeline runs (Fig 11). The release passes data quality rules and models are re-trained and promoted by the gate. Notes are stored and tagged and then used to re-train and promote model M5. Fig 12 shows the log and gate outcome for this release run.");
image("screenshots/09_insights_after_mild_release.png", "Insights following light release and claim notes", 6.0, 8.0);
image("screenshots/10_run_detail_promoted.png", "Pipeline run 2: Log and gate outcome for automatic promotion", 6.0);
p("Later, when Dana requests the same type of insurance again, model version 4 and today’s factor are used to price her quote. Her premium increases slightly to $19.85 as the light release does not alter Texas’s position relative to the national average (Fig 13). However, the initial quote retains both its original factor and premium since these were copied to the quote line.");
image("screenshots/12_requote_after_retrain.png", "New quote for same prospect priced using re-trained model", 6.0);
p("Then a ‘bad’ file (lacking the CHECKUP column) is added to the lake. Processing halts at the data quality stage and the current champions remain (Fig 14).");
image("screenshots/13_run_rejected_dq.png", "Pipeline run 4: Bad release quarantined by data quality rules", 6.0);
p("Finally, a 2027 release alters some South West and Appalachian states. Whilst the candidate passes both performance and fairness checks, three districts would change by > 5% – so the gate retains it (Fig 15). An actuary then approves this candidate using the Insights page (Fig 16). Following this, both models become champions and the relevant factors come into effect. Dana’s third quote now has a higher price – $20.80 – because the factor for TX district 3 has increased from 1.0375 to 1.0874 (Fig 17). For a New York prospect, the same model was used to produce quote 600005 – with base price $20.40 and factor 0.9472 giving a total monthly premium (including spouse add-on) of $22.54.");
image("screenshots/14_insights_held_for_actuary.png", "Pipeline run 5: Candidate for actuarial approval", 6.0, 8.2);
image("screenshots/16_insights_after_approval.png", "Insights following actuary’s authorisation", 6.0, 8.2);
image("screenshots/17_requote_after_approval.png", "Third quote for same prospect following authorised regional update", 6.0);

H2("5.3 Query and denormalisation");
p("All queries sent by the workflow at various stages were analysed using `EXPLAIN (ANALYZE, BUFFERS)` (`tests/benchmark_part4.py` – median of 7 ‘warm’ runs). As shown in Table 9, all quote-related queries use an index and access between 2 and 39 blocks. Most are covered by the Part III indexes – the hash index on tax token is used for UC-2 and a partial index on REFER (created in Part III specifically for the underwriting worklist) is used on the underwriting page. For looking up the current factor, the primary key (product_code, territory_id, effective_date) is scanned in reverse order and limited to 1 – so regardless of how many historical factors are stored in the table, only 3 blocks are accessed to identify the current factor. The accumulation rule (R04) also accesses the prospect index for each quarterly quote partition – as noted previously for W4 in Part III this amounts to just 0.09ms and is therefore acceptable.");
table(["Query", "Access", "Median (ms)", "Blocks"], [
  ["W1 Applicant by tax token (UC-2)", "Hash index ix_party_token_hash", "0.004", "2"],
  ["W6b Current factor (UC-3)", "PK reverse scan, LIMIT 1", "0.006", "3"],
  ["W6c County risk of champions (UC-6)", "PK of county_risk_score", "0.025", "10"],
  ["W9 Referral worklist – latest 25 (UC-6a)", "Partial index ix_application_open", "0.009", "5"],
  ["W10 Case information", "ix_wf_case (case_type, case_id, occurred_at)", "0.005", "2"],
  ["W11 Accumulation check (R04)", "Prospect index per quote partition", "0.088", "39"],
  ["W12 Dashboard funnel from mv_quote_funnel", "Scan of 300-row materialised view", "0.052", "8"],
  ["W12b Same funnel from base tables", "Scan of 600,000 quotes and join", "124.0", "8,871"],
], [3300, 3460, 1300, 1300], "Optimised workflow queries", { right: [2, 3] });
p("Two types of denormalisation were deliberately used. First, a ‘factor snapshot’ – both quote lines and quotes store the factor used to price them and the model version together with the factor’s effective date. A normalised approach would join to `rating_factor` to obtain information – but would show the wrong price where a new factor becomes available. Here, however, copying this information is essential to ensure correct and auditable information. Secondly, a materialised view (`mv_quote_funnel`) is used for the dashboard. As mentioned, reading the funnel by risk tier from base tables accesses 8,871 blocks and takes 124ms. The materialised view provides the same information in just 0.05ms. Furthermore, the pipeline refreshes this view automatically following each promotion – when risk tiers are updated.");
H2("5.4 Optimisations");
p("As mentioned, an ORM facilitates writing code which issues more statements than are actually required. For example, the underwriting page displays 25 applications and for each shows the relevant quote, party and county together with quote lines and their products. Using default ‘lazy’ loading, SQLAlchemy issued 97 statements to achieve this. However, the page now specifies how to load information – using `joinedload` for many-to-one associations so that they are fetched in the same SQL join as the applications; and `selectinload` for one-to-many quote lines so that all lines are obtained in a single IN statement. As a result, only 2 statements were required and the time reduced to 3.9ms (Table 10). Associations which are always required (such as County.state and QuoteLine.product) are defined with `lazy=\"joined\"` in the mapping definitions.");
table(["Technique", "Statements", "Time (ms)"], [
  ["Underwriting page – lazy loading (N+1)", "97", "30.9"],
  ["Underwriting page – joinedload and selectinload", "2", "3.9"],
  ["2000 audit events – add() and flush per row", "2000", "474.2"],
  ["2000 audit events – bulk insert (insertmanyvalues)", "2", "26.6"],
], [5560, 1900, 1900], "Impact of ORM loading and batch techniques", { right: [1, 2] });
p("As noted above, objects were also written using these approaches. Writing objects individually resulted in one INSERT statement per row. However, with SQLAlchemy 2.0, rows are grouped into batches for insertion – providing 18x faster processing for 2000 workflow events. Within a use case, the session only flushes to obtain generated keys (for example, party identifier prior to address and application identifier prior to events) – all other information is sent at commit time. Setting `expire_on_commit=False` prevents objects being reloaded after the transaction has completed – which would occur had they been accessed by the page. Finally, the engine manages a pool of database connections so that each request does not incur the cost of establishing a new database connection.");

// ------------------------------------------------------------------ 6
H1("6. Final architecture");
p("A reference architecture comprises key principles, a framework, and a structured approach to designing, implementing and operating solutions. It also involves an overall governance structure. Fig 18 illustrates the final architecture for this project. It extends the Part III architecture by making the business domain explicit (including processes, rules and capabilities as well as data) and recognising the ‘governed tables’ pattern as the mechanism for interlinking different domains (as implemented in Part IV).");
image("figures/refarch.png", "Final cross-domain reference architecture", 6.5);
H2("6.1 Principles");
p("Six key principles inform all solution design decisions. Like a large organisation’s front-line statement of key values, all business units are expected to adhere to these.");
table(["Principle", "Description", "Part IV"], [
  ["P1 Single governed source", "Each fact has one owner and one authoritative source in the ODS", "Parties are looked-up by token (before creating new parties). Lake links to ODS."],
  ["P2 Operational and analytical data separated", "Analytics never write to OLTP tables. OLTP only read from analytics via governed tables", "Pipeline only writes to rating_factor and county_risk_score."],
  ["P3 Traceable", "All pricing and decisions can be traced to specific models, data sets and people", "Factor snapshot (on quote lines), workflow_event, pipeline_run and lineage."],
  ["P4 Business-level insight", "No individual health scores derived from external sources", "Counties, districts and employers are scored by models. Only revealed medical conditions are used to refer cases."],
  ["P5 Automate and refer", "Standard processes are automated. Unusual and significant cases are decided by people", "Automatically authorised vs referred. Gate promotes models vs actuarial authorisation."],
  ["P6 Secured by classification", "Data is protected according to its classification (PUBLIC, CONFIDENTIAL and PHI)", "Claim notes are stored as PHI. Tax IDs are tokenised. Different database roles for analysts, data-stewards and application (Part II). Secure communications to managed database server (TLS)."],
], [2100, 3400, 3860], "Reference architecture principles");
H2("6.2 Structure");
p("As with TOGAF, this framework identifies four domains. The business domain contains the product, sales, underwriting and risk management capabilities as well as the processes (Section 2) and rules. The application domain contains the workflow application and data-driven component – which only communicate via governed tables. In the DIKW domain, data comprise both new releases and ODS records plus claim notes. Information is processed indicators, the feature view and note tags. Knowledge includes risk scores, groupings and anomalies. Wisdom comprises authorised factors and underwriting decisions which make use of knowledge. Finally, the infrastructure domain contains the PostgreSQL (Azure Flexible Server), lake (ADLS Gen2) and computing resources for both application and watcher.");
H2("6.3 Planning, development and operation");
p("As mentioned, a four-stage roadmap was followed for this project – first the conceptual model, then the logical model and lake; followed by physical design and models; and finally the integrated solution. Each stage was delivered and reviewed prior to commencing the next – to allow subsequent stages to build upon successfully completed earlier stages. To facilitate this, the repository and script `setup_db.sh` are used to re-create both the database and initial models – allowing environments to be re-established at any time. Operation is largely automated with the pipeline run by the watcher and the gate determining which models to promote routinely. The model registry, pipeline and workflow logs provide information to help operators understand what has occurred and why. As mentioned, the same components are provisioned in the cloud by Part III Azure scripts.");
H2("6.4 Control");
p("Governance encompasses all processes and mechanisms to ensure that solutions conform to key principles. Table 12 lists the areas specified in the brief and how the solution addresses them.");
table(["Governance area", "Solution measures"], [
  ["Metadata", "All files are described by lake.data_source, data_asset and dataset_version – specifying owner, area, format and classification together with a hash. All indicators are documented by health_measure."],
  ["Data quality", "Table 5 rules are executed prior to data curation. Non-compliant releases are quarantined (run 4). Database and rule-checked inputs are used in workflow."],
  ["Data lifecycle", "RAW files are fixed and versioned. Curated versions are related using lineage. Documents (both claim notes and policies) are retained for 10 years. Quote partitions are separated by quarter (Part III)."],
  ["Preventing data loss", "Each use case is contained within one transaction. Write-ahead log and Azure zone-backup facilities protect against data loss. Previously authorised models and factors are retained and never overwritten."],
  ["Preventing data leakage", "Tax IDs are tokenised prior to storage. Claim notes are classified as PHI and checked for SSN patterns. Separate database roles exist for analysts, data-stewards and application (Part II). Secure communications to managed database server (TLS)."],
  ["Avoiding bias in socio-technical systems", "Protected attributes are never used as model features. Fairness is checked by urbanity quartile for all pipeline runs and also by minority proportion where the CONFIDENTIAL Census data-set is available. Model M2 is limited to triage."],
  ["Controlling decision making", "Models never reject applicants. They may only refer cases to people or modify prices (between 0.85 and 1.20) with a 0.5 weight – and changes of > 5% require actuarial intervention."],
  ["Accountability and transparency", "Model registry (with author and date) and pipeline gate outcomes are recorded. All quotes show which model and factor were used to price them. All actions and responsible parties are shown in workflow_event."],
], [2500, 6860], "Data and model governance in the solution");
H3("Fairness");
p("As described in Part III, a confidential minority share asset is held in the ‘clean’ section of the Azure lake and is not included in the shared area. Where this asset is not available, the gate evaluates M1 across urbanity quartiles – and in our example, these were within 0.15 percentage points. When available, the gate automatically accesses the Census asset and in practice should operate using both assets.");

// ------------------------------------------------------------------ 7
H1("7. Conclusions and constraints");
p("Part IV combined the outputs from Parts I to III to provide a single solution which processes from a customer’s initial query through to policy issuance and maintains its own risk models. Four new data drops (three releases and one batch of claim notes) together with the initial set-up resulted in five executions – two automatic promotions (runs 2 and 3), one rejected release and one candidate approved by an actuary. No code reprogramming or re-starts were required for any of these and each policy could be traced back to the model used to produce it. As indicated, the ORM enabled easy understanding of the solution code and the analysis shows that, with appropriate data loading approaches, the additional processing imposed by the ORM remains limited.");
p("New releases are generated using actual 2025 data and therefore the time-based evaluation undertaken by the gate is favourable. Similarly, the claim notes are artificial and so M5 results represent a maximum. Both underwriting and actuarial approvals were carried out by me. Furthermore, the example was executed using a locally installed PostgreSQL 16 database with identical settings to those used for the Azure server – not on Azure. A web-hosted version of the example uses a simplified data version and does not execute the training process. As mentioned earlier, a genuine insurance firm would incorporate all recognised rating factors (by its actuaries) to the basic ratebook multiplied by region factor used here to form its policies.");

// ------------------------------------------------------------------ appendix
H1("Appendix A – Code and running");
table(["Path", "Content"], [
  ["part1/", "Part I, Entity Relationship diagram and DBML"],
  ["part2/", "Part II, logical database definition and lake definition and metadata"],
  ["part3/", "Part III, physical database definition, benchmarking, machine learning and models, and curated lake data. Also Azure scripts."],
  ["part4/sql/20_part4_workflow.sql", "Part IV (Table 4)"],
  ["part4/eda_app/", "Database (db.py), models (ORM, models.py), process and rules (workflow.py) and web interface and REST (web.py and templates)."],
  ["part4/datadriven/", "Lake (detection, quality and curation – lake.py), training and pipeline (process, gate and approvals) and scheduler (watcher) scripts."],
  ["part4/tools/", "simulate_release.py and simulate_notes.py."],
  ["part4/tests/", "Smoke tests and screenshots (for end-to-end example) and benchmark_part4.py."],
  ["part4/docs/", "Figures and sources, screenshots and benchmark_part4.csv and e2e_log.json."],
  ["part4/setup_db.sh", "Re-creates the database using both Part III and Part IV scripts and initialises the models."],
], [3000, 6360], "Structure");
p(`A web-based example of the solution is available at ${LIVE}. Detailed guidance (including a sample execution script) for operating on a Mac is provided in part4/RUN_ON_MAC.md.`);
p("To execute the solution, first install PostgreSQL 16 together with the packages listed in part4/requirements.txt. Then execute the script `./setup_db.sh` in the part4 directory (which takes around four minutes). Finally launch the solution using `python3 -m eda_app.web` and view it at http://localhost:5000. To also activate the lake monitoring functionality as part of the solution, set the environment variable `EDA_SCHEDULER=1`. Alternatively, the monitoring can be executed as a separate process using `python3 -m datadriven.scheduler --interval 60`. New data is incorporated using the two tools in part4/tools.");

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
