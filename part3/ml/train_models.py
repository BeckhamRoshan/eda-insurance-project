import json, os, warnings
from pathlib import Path
warnings.filterwarnings("ignore")

import joblib
import numpy as np
import pandas as pd
import psycopg2
import psycopg2.extras
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression, LogisticRegression, RidgeCV
from sklearn.metrics import (accuracy_score, f1_score, mean_absolute_error, mean_squared_error, precision_score,
                             r2_score, recall_score, roc_auc_score, roc_curve, silhouette_score, classification_report)
from sklearn.model_selection import GroupKFold, KFold, cross_val_predict, train_test_split
from sklearn.multiclass import OneVsRestClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler, MultiLabelBinarizer
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from scipy.stats import spearmanr

RNG = 2433
HERE = Path(__file__).parent
OUT, FIG, MOD = HERE / "outputs", HERE / "figures", HERE / "models"
for d in (OUT, FIG, MOD):
    d.mkdir(exist_ok=True)
LAKE = HERE.parent / "datalake" / "lake"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight"})
C1, C2, C3, C4 = "#2f5597", "#c55a11", "#548235", "#7030a0"

conn = psycopg2.connect(host=os.environ.get("PGHOST", "/tmp"), user=os.environ.get("PGUSER", "postgres"),
                        dbname=os.environ.get("PGDATABASE", "eda"))
conn.autocommit = True
q = lambda sql: pd.read_sql(sql, conn)

df = q("""SELECT f.*, c.state_fips, s.state_code AS state_abbr, c.county_name
          FROM analytics.mv_county_features f
          JOIN ref.county c ON c.county_fips = f.county_fips
          JOIN ref.state s ON s.state_fips = c.state_fips""")
df["log_density"] = np.log10(df["pop_density"].clip(lower=0.1))
FEATURES = ["smoking", "inactivity", "short_sleep", "binge", "uninsured", "checkup",
            "adult_share", "log_density", "unemployment"]
LABELS = {"smoking": "Current smoking %", "inactivity": "No leisure physical activity %",
          "short_sleep": "Short sleep %", "binge": "Binge drinking %", "uninsured": "Uninsured 18-64 %",
          "checkup": "Routine check-up %", "adult_share": "Adults 18+ share %",
          "log_density": "log10 population density", "unemployment": "Unemployment %"}
CONDITIONS = ["diabetes", "chd", "cancer", "highchol", "obesity", "copd"]
d = df.dropna(subset=FEATURES + CONDITIONS).reset_index(drop=True)
X, groups = d[FEATURES].values, d["state_fips"].values
print(f"modelling frame: {len(d)} counties, {d.state_fips.nunique()} states (KY, PA absent from PLACES 2025)")
d[["county_fips", "state_abbr", "county_name"] + FEATURES + CONDITIONS + ["population"]].to_csv(OUT / "model_frame.csv", index=False)

gkf = GroupKFold(n_splits=5)
kf = KFold(n_splits=5, shuffle=True, random_state=RNG)
summary = {}

y = d["diabetes"].values
regs = {
    "Linear regression": make_pipeline(StandardScaler(), LinearRegression()),
    "Ridge (CV alpha)": make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13))),
    "Random forest": RandomForestRegressor(n_estimators=400, min_samples_leaf=3, random_state=RNG, n_jobs=-1),
    "Gradient boosting": HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, random_state=RNG),
}
rows, preds = [], {}
for name, m in regs.items():
    for cvname, cv in [("state-grouped", gkf), ("random", kf)]:
        p = cross_val_predict(m, X, y, cv=cv, groups=groups if cvname == "state-grouped" else None)
        rows.append([name, cvname, r2_score(y, p), mean_absolute_error(y, p), mean_squared_error(y, p) ** 0.5])
        if cvname == "state-grouped":
            preds[name] = p
m1 = pd.DataFrame(rows, columns=["model", "cv", "R2", "MAE", "RMSE"]).round(3)
m1.to_csv(OUT / "m1_regression_metrics.csv", index=False)
print("\nM1 diabetes prevalence regression\n", m1.to_string(index=False))
best_name = m1[m1.cv == "state-grouped"].sort_values("R2", ascending=False).iloc[0]["model"]
best = regs[best_name].fit(X, y)
joblib.dump(best, MOD / "m1_diabetes_regressor.joblib")
pi = permutation_importance(best, X, y, n_repeats=15, random_state=RNG)
imp = pd.Series(pi.importances_mean, index=[LABELS[f] for f in FEATURES]).sort_values()
imp.to_csv(OUT / "m1_permutation_importance.csv")
lin = regs["Linear regression"].fit(X, y)
coef = pd.Series(lin[-1].coef_, index=FEATURES).round(3)
coef.to_csv(OUT / "m1_linear_std_coefficients.csv")
summary["M1"] = dict(best=best_name, r2=float(m1[(m1.model == best_name) & (m1.cv == "state-grouped")].R2.iloc[0]),
                     mae=float(m1[(m1.model == best_name) & (m1.cv == "state-grouped")].MAE.iloc[0]))

fig, ax = plt.subplots(1, 2, figsize=(10, 3.9))
p = preds[best_name]
ax[0].scatter(y, p, s=5, alpha=0.4, color=C1)
lim = [min(y.min(), p.min()) - 0.5, max(y.max(), p.max()) + 0.5]
ax[0].plot(lim, lim, color="#444", lw=0.8, ls="--")
ax[0].set(xlabel="Actual diabetes prevalence % (CDC PLACES 2025)", ylabel="Predicted (held-out states)",
          title=f"M1 {best_name}: R² = {summary['M1']['r2']:.2f}, MAE = {summary['M1']['mae']:.2f} pp")
ax[1].barh(imp.index, imp.values, color=C1)
ax[1].set(xlabel="Permutation importance (drop in R²)", title="What drives county diabetes prevalence")
fig.tight_layout(); fig.savefig(FIG / "m1_regression.png"); plt.close(fig)

z = (d[CONDITIONS] - d[CONDITIONS].mean()) / d[CONDITIONS].std()
d["burden_index"] = z.mean(axis=1)
thr = d["burden_index"].quantile(0.75)
yc = (d["burden_index"] >= thr).astype(int).values
clfs = {
    "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
    "Decision tree": DecisionTreeClassifier(max_depth=5, min_samples_leaf=20, random_state=RNG),
    "k-nearest neighbours": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=15)),
    "SVM (RBF)": make_pipeline(StandardScaler(), SVC(C=1.0, probability=True, random_state=RNG)),
    "Random forest": RandomForestClassifier(n_estimators=400, min_samples_leaf=3, random_state=RNG, n_jobs=-1),
    "Neural network (MLP)": make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(32, 16), alpha=1e-3,
                                                                         max_iter=2000, random_state=RNG)),
    "Naive Bayes": make_pipeline(StandardScaler(), GaussianNB()),
}
rows, probs = [], {}
for name, m in clfs.items():
    pr = cross_val_predict(m, X, yc, cv=gkf, groups=groups, method="predict_proba")[:, 1]
    pl = (pr >= 0.5).astype(int)
    probs[name] = pr
    rows.append([name, accuracy_score(yc, pl), precision_score(yc, pl), recall_score(yc, pl),
                 f1_score(yc, pl), roc_auc_score(yc, pr)])
m2 = pd.DataFrame(rows, columns=["model", "accuracy", "precision", "recall", "F1", "ROC_AUC"]).round(3)
m2 = m2.sort_values("ROC_AUC", ascending=False)
m2.to_csv(OUT / "m2_classifier_comparison.csv", index=False)
print(f"\nM2 high-burden county classifier (top quartile, threshold z={thr:.2f}, base rate {yc.mean():.2f})\n", m2.to_string(index=False))
best_clf_name = m2.iloc[0]["model"]
best_clf = clfs[best_clf_name].fit(X, yc)
joblib.dump(best_clf, MOD / "m2_high_burden_classifier.joblib")
summary["M2"] = dict(best=best_clf_name, auc=float(m2.iloc[0].ROC_AUC), f1=float(m2.iloc[0].F1), base_rate=float(yc.mean()))

fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.9))
mm = m2.set_index("model")[["accuracy", "precision", "recall", "F1", "ROC_AUC"]]
mm.plot.barh(ax=ax[0], width=0.8, color=[C1, C2, C3, C4, "#999999"])
ax[0].set(xlim=(0.4, 1.0), xlabel="Score (state-grouped 5-fold CV)", ylabel="", title="M2 algorithm comparison")
ax[0].invert_yaxis(); ax[0].legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.45, -0.16), ncol=5, frameon=False)
for name in m2.model:
    fpr, tpr, _ = roc_curve(yc, probs[name])
    ax[1].plot(fpr, tpr, lw=1.1, label=f"{name} ({roc_auc_score(yc, probs[name]):.3f})")
ax[1].plot([0, 1], [0, 1], ls="--", color="#888", lw=0.8)
ax[1].set(xlabel="False-positive rate", ylabel="True-positive rate", title="ROC curves")
ax[1].legend(fontsize=6.5)
fig.tight_layout(); fig.savefig(FIG / "m2_classifiers.png"); plt.close(fig)

CL_FEATS = CONDITIONS + ["smoking", "inactivity", "uninsured", "short_sleep"]
Zc = StandardScaler().fit_transform(d[CL_FEATS])
sil, inert = {}, {}
for k in range(2, 9):
    km = KMeans(n_clusters=k, n_init=20, random_state=RNG).fit(Zc)
    sil[k], inert[k] = silhouette_score(Zc, km.labels_), km.inertia_
k_best = max((k for k in sil if k >= 3), key=sil.get)
km = KMeans(n_clusters=k_best, n_init=50, random_state=RNG).fit(Zc)
d["cluster"] = km.labels_
order = d.groupby("cluster")["burden_index"].mean().sort_values().index
remap = {old: new for new, old in enumerate(order)}
d["cluster"] = d["cluster"].map(remap)
prof = d.groupby("cluster").agg(counties=("county_fips", "size"), population_m=("population", lambda s: s.sum() / 1e6),
                                **{c: (c, "mean") for c in CL_FEATS + ["log_density"]}).round(2)
NAMES = {0: "Low risk, urban / better access", 1: "High uninsured, diabetes-prone (TX / Southwest)",
         2: "Rural Midwest, cancer & heart (older)", 3: "High risk, Southeast & Appalachia"}
if k_best != 4:
    NAMES = {i: f"Segment {i}" for i in range(k_best)}
prof.insert(0, "segment", [NAMES[i] for i in prof.index])
prof.to_csv(OUT / "m3_cluster_profiles.csv")
pd.DataFrame({"k": list(sil), "silhouette": np.round(list(sil.values()), 3), "inertia": np.round(list(inert.values()))}
             ).to_csv(OUT / "m3_k_selection.csv", index=False)
joblib.dump(km, MOD / "m3_kmeans.joblib")
print(f"\nM3 K-means k={k_best} silhouette={sil[k_best]:.3f}\n", prof.to_string())
summary["M3"] = dict(k=int(k_best), silhouette=float(sil[k_best]))

pca = PCA(n_components=2, random_state=RNG).fit(Zc)
P2 = pca.transform(Zc)
fig, ax = plt.subplots(1, 2, figsize=(10.5, 3.9), gridspec_kw={"width_ratios": [1.4, 1]})
cols = ["#548235", "#2f5597", "#c55a11", "#c00000", "#7030a0", "#999999", "#000000", "#bf9000"]
for c in range(k_best):
    s = d.cluster == c
    ax[0].scatter(P2[s, 0], P2[s, 1], s=5, alpha=0.5, color=cols[c], label=f"{c}: {NAMES[c]} ({s.sum()})")
ax[0].set(xlabel=f"PC1 ({pca.explained_variance_ratio_[0]*100:.0f}% of variance)",
          ylabel=f"PC2 ({pca.explained_variance_ratio_[1]*100:.0f}%)", title=f"M3 K-means county segments (k={k_best})")
ax[0].legend(fontsize=7, markerscale=3)
heat = prof[CL_FEATS]
hz = (heat - d[CL_FEATS].mean()) / d[CL_FEATS].std()
im = ax[1].imshow(hz.values, cmap="RdBu_r", vmin=-1.6, vmax=1.6, aspect="auto")
ax[1].set_xticks(range(len(CL_FEATS)), CL_FEATS, rotation=60, ha="right", fontsize=7)
ax[1].set_yticks(range(k_best), [f"{i}" for i in range(k_best)])
for i in range(k_best):
    for j in range(len(CL_FEATS)):
        ax[1].text(j, i, f"{heat.values[i, j]:.0f}", ha="center", va="center", fontsize=6.5)
ax[1].set(title="Segment profile (mean %, colour = z-score)", ylabel="segment")
fig.tight_layout(); fig.savefig(FIG / "m3_clusters.png"); plt.close(fig)

res = y - preds[best_name]
d["pred_diabetes"] = preds[best_name]
d["residual_z"] = (res - res.mean()) / res.std()
anom = d.loc[d.residual_z.abs() >= 2.5, ["county_fips", "county_name", "state_abbr", "population", "diabetes",
                                         "pred_diabetes", "residual_z"]].sort_values("residual_z", ascending=False)
anom.round(2).to_csv(OUT / "m4_anomalies.csv", index=False)
print(f"\nM4 anomalies |z|>=2.5: {len(anom)} counties ({(anom.residual_z > 0).sum()} above expectation)")
print(anom.head(8).round(2).to_string(index=False))
summary["M4"] = dict(n_anomalies=int(len(anom)), above=int((anom.residual_z > 0).sum()))

rng = np.random.default_rng(RNG)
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

def make_note(conds):
    parts = list(rng.choice(FILL, size=rng.integers(2, 5), replace=False))
    for c in conds:
        if rng.random() < 0.08:
            continue
        parts += list(rng.choice(VOC[c], size=rng.integers(1, 3), replace=False))
    for _ in range(rng.integers(0, 3)):
        if rng.random() < 0.4:
            neg = rng.choice([k for k in ALLC if k not in conds])
            parts.append(rng.choice(NEG[neg]))
    if rng.random() < 0.10:
        other = rng.choice([k for k in ALLC if k not in conds])
        parts.append("history of " + rng.choice(VOC[other]))
    if not conds or rng.random() < 0.3:
        parts += list(rng.choice(VOC["NONE"], size=rng.integers(1, 3), replace=False))
    rng.shuffle(parts)
    return "; ".join(parts) + "."

docs = q("""SELECT d.document_id, cd.claim_number, cd.claim_date,
                   string_agg(dg.icd10_category, ',' ORDER BY dg.diagnosis_seq) AS cats
            FROM lake.document d
            JOIN lake.claim_document cd ON cd.document_id = d.document_id
            JOIN ods.claim_diagnosis dg ON dg.claim_number = cd.claim_number AND dg.claim_date = cd.claim_date
            GROUP BY 1, 2, 3""")
docs["conds"] = docs.cats.map(lambda s: sorted({CAT2COND[c] for c in s.split(",") if c in CAT2COND}))
docs["note_text"] = docs.conds.map(make_note)
(LAKE / "raw" / "claim_notes" / "ingest_date=2026-12-03").mkdir(parents=True, exist_ok=True)
docs[["document_id", "claim_number", "claim_date", "note_text"]].to_parquet(
    LAKE / "raw" / "claim_notes" / "ingest_date=2026-12-03" / "claim_notes_synthetic.parquet", index=False)

mlb = MultiLabelBinarizer(classes=["CVD", "DIAB", "TUMOR", "HLIP", "OBES", "CRD"])
Y = mlb.fit_transform(docs.conds)
tr, te = train_test_split(np.arange(len(docs)), test_size=0.25, random_state=RNG)
vec = TfidfVectorizer(ngram_range=(1, 3), min_df=2, sublinear_tf=True)
Xt = vec.fit_transform(docs.note_text)
nlp = OneVsRestClassifier(LogisticRegression(max_iter=2000, C=4.0)).fit(Xt[tr], Y[tr])
Pte = nlp.predict_proba(Xt[te])
Yhat = (Pte >= 0.5).astype(int)
rep = classification_report(Y[te], Yhat, target_names=mlb.classes_, output_dict=True, zero_division=0)
KW = {"CVD": ["chest pain", "hypertension", "stent", "ecg", "angina", "blood pressure", "cardiology", "atrial", "stroke"],
      "DIAB": ["diabet", "hba1c", "metformin", "insulin", "glucose", "dm ", "retinopathy", "neuropathy", "endocrin"],
      "TUMOR": ["biopsy", "oncology", "chemo", "mass", "carcinoma", "radiation", "markers", "lesion"],
      "HLIP": ["ldl", "statin", "lipid", "cholesterol", "triglycerides"],
      "OBES": ["bmi", "bariatric", "obesity", "weight"],
      "CRD": ["copd", "inhaler", "spirometry", "nebulizer", "asthma", "shortness of breath", "oxygen", "pulmonolog"]}
txt_te = docs.note_text.values[te]
Ykw = np.array([[int(any(k in t for k in KW[c])) for c in mlb.classes_] for t in txt_te])
kw_micro = f1_score(Y[te], Ykw, average="micro"); kw_macro = f1_score(Y[te], Ykw, average="macro")
m5 = pd.DataFrame(rep).T.loc[list(mlb.classes_) + ["micro avg", "macro avg"], ["precision", "recall", "f1-score", "support"]].round(3)
m5.loc["keyword baseline (micro)", "f1-score"] = round(kw_micro, 3)
m5.loc["keyword baseline (macro)", "f1-score"] = round(kw_macro, 3)
m5.to_csv(OUT / "m5_nlp_metrics.csv")
print(f"\nM5 claim-note tagger: {len(docs)} notes, test {len(te)}\n", m5.to_string())
joblib.dump((vec, nlp, mlb), MOD / "m5_note_tagger.joblib")
summary["M5"] = dict(notes=int(len(docs)), micro_f1=float(m5.loc["micro avg", "f1-score"]),
                     macro_f1=float(m5.loc["macro avg", "f1-score"]),
                     keyword_micro_f1=float(round(kw_micro, 3)))
Pall = nlp.predict_proba(Xt)
tags = [(int(did), "CONDITION", mlb.classes_[j], round(float(Pall[i, j]), 3))
        for i, did in enumerate(docs.document_id) for j in range(len(mlb.classes_)) if Pall[i, j] >= 0.5]

aud = pd.read_parquet(LAKE / "cleaned" / "census_race_audit.parquet")
fa = d.merge(aud, on="county_fips", how="left")
fa["p_high"] = probs[best_clf_name]
fa["minority_q"] = pd.qcut(fa.minority_pct, 4, labels=["Q1 lowest", "Q2", "Q3", "Q4 highest"])
tab = fa.groupby("minority_q", observed=True).agg(counties=("county_fips", "size"),
                                                  mean_minority_pct=("minority_pct", "mean"),
                                                  actual_high_burden=("burden_index", lambda s: (s >= thr).mean()),
                                                  predicted_p_high=("p_high", "mean"),
                                                  pred_diabetes=("pred_diabetes", "mean"),
                                                  actual_diabetes=("diabetes", "mean")).round(3)
tab["gap_pp"] = ((tab.predicted_p_high - tab.actual_high_burden) * 100).round(1)
fa["err"] = fa.pred_diabetes - fa.diabetes
tab["mean_error_diab_pp"] = fa.groupby("minority_q", observed=True)["err"].mean().round(2)
rho = spearmanr(fa.minority_pct, fa.p_high, nan_policy="omit")[0]
tab.to_csv(OUT / "fa_fairness_audit.csv")
print(f"\nFairness audit (protected attribute NOT a feature). Spearman(minority %, P(high)) = {rho:.2f}\n", tab.to_string())
summary["FA"] = dict(spearman_minority_phigh=float(round(rho, 3)),
                     max_abs_gap_pp=float(tab.gap_pp.abs().max()),
                     max_abs_diab_err_pp=float(tab.mean_error_diab_pp.abs().max()))

cur = conn.cursor()
cur.execute("DELETE FROM lake.document_tag; DELETE FROM analytics.rating_factor; DELETE FROM analytics.account_risk_profile;"
            "DELETE FROM analytics.county_risk_score; DELETE FROM analytics.model_version;")
mv = [
 (1, 103, None, None, json.dumps(m1[m1.model == best_name].to_dict("records")), "county_diabetes_prevalence", "1.0.0",
  best_name, "CANDIDATE", "fairness_audit.csv: max |error| by minority quartile "
  f"{summary['FA']['max_abs_diab_err_pp']} pp", "models/m1_diabetes_regressor.joblib"),
 (2, 103, None, None, json.dumps(m2.iloc[0].to_dict()), "county_high_chronic_burden", "1.0.0", best_clf_name,
  "CANDIDATE", f"Spearman(minority, P(high)) = {summary['FA']['spearman_minority_phigh']}; calibration gap max "
  f"{summary['FA']['max_abs_gap_pp']} pp", "models/m2_high_burden_classifier.joblib"),
 (3, 103, None, None, json.dumps(summary["M3"]), "county_risk_segments", "1.0.0", f"K-means k={k_best}", "CANDIDATE",
  None, "models/m3_kmeans.joblib"),
 (4, None, None, None, json.dumps(summary["M5"]), "claim_note_condition_tagger", "1.0.0",
  "TF-IDF 1-3gram + one-vs-rest logistic regression", "APPROVED", "notes are PHI; outputs stay in lake.document_tag",
  "models/m5_note_tagger.joblib"),
]
psycopg2.extras.execute_values(cur, """INSERT INTO analytics.model_version (model_version_id, trained_on_version_id,
    approved_at, approved_by, metrics, model_name, version_label, algorithm, model_status, fairness_review_ref, artifact_path)
    OVERRIDING SYSTEM VALUE VALUES %s""", mv)
cur.execute("UPDATE analytics.model_version SET approved_at = now(), approved_by = 'bf2568 (course project)' WHERE model_version_id = 4")

full = df.copy()
ok = full[FEATURES].notna().all(axis=1)
full.loc[ok, "pred"] = best.predict(full.loc[ok, FEATURES].values)
full.loc[ok, "p_high"] = best_clf.predict_proba(full.loc[ok, FEATURES].values)[:, 1]
full = full.merge(d[["county_fips", "cluster", "residual_z"]], on="county_fips", how="left")
full["tier"] = np.where(full.p_high >= 0.6, "HIGH", np.where(full.p_high >= 0.25, "MEDIUM", "LOW"))
scores = [(r.county_fips, 1, "2026-12-03", None if pd.isna(r.pred) else round(r.pred, 4),
           None if pd.isna(r.diabetes) else r.diabetes,
           None if pd.isna(r.p_high) else round(r.p_high, 4),
           None if pd.isna(r.residual_z) else round(r.residual_z, 4),
           None if pd.isna(r.cluster) else int(r.cluster), None if pd.isna(r.p_high) else r.tier)
          for r in full.itertuples()]
psycopg2.extras.execute_values(cur, """INSERT INTO analytics.county_risk_score (county_fips, model_version_id, scored_at,
    predicted_value, actual_value, high_risk_prob, residual_z, cluster_id, risk_tier) VALUES %s""", scores)

nat = np.average(full.loc[ok, "pred"], weights=full.loc[ok, "population"])
tcm = q("SELECT tc.territory_id, tc.county_fips FROM ods.territory_county tc JOIN ods.sales_territory t "
        "ON t.territory_id = tc.territory_id WHERE t.level = 'DISTRICT'")
tf = tcm.merge(full.loc[ok, ["county_fips", "pred", "population"]], on="county_fips")
tf = tf.groupby("territory_id").apply(lambda g: np.average(g.pred, weights=g.population)).rename("pred").reset_index()
tf["factor"] = (1 + 0.5 * (tf.pred / nat - 1)).clip(0.85, 1.20).round(4)
DRIVERS = "M1 predicted diabetes from CHECKUP, ACCESS2, LPA, CSMOKING, BINGE, UNEMP_RATE, POP_DENSITY, ADULT_SHARE, SLEEP"
rf = [(p, int(r.territory_id), "2027-01-01", 1, float(r.factor), DRIVERS, False)
      for r in tf.itertuples() for p in ["AH01", "AH02", "AH03"]]
psycopg2.extras.execute_values(cur, """INSERT INTO analytics.rating_factor (product_code, territory_id, effective_date,
    model_version_id, factor, driver_measures, approved) VALUES %s""", rf)
tf.round(4).to_csv(OUT / "rating_factor_proposal.csv", index=False)
full[ok][["county_fips", "state_abbr", "county_name", "pred", "p_high", "tier"]].round(4).to_csv(OUT / "county_scores.csv", index=False)
psycopg2.extras.execute_values(cur, """INSERT INTO lake.document_tag (document_id, tag_type, tag_value, confidence)
    VALUES %s""", [(a, b, c, e) for a, b, c, e in tags])
cur.execute("UPDATE lake.document_tag SET model_version_id = 4")
cur.execute("""INSERT INTO analytics.account_risk_profile (account_id, as_of_date, model_version_id, condition_code,
                   expected_prevalence, risk_index, risk_tier)
               SELECT a.account_id, DATE '2026-12-03', 2, 'DIAB', round(s.predicted_value / 100, 4),
                      s.high_risk_prob, s.risk_tier
               FROM ods.account a JOIN ref.address ad ON ad.address_id = a.location_address_id
               JOIN analytics.county_risk_score s ON s.county_fips = ad.county_fips AND s.model_version_id = 1
               WHERE s.high_risk_prob IS NOT NULL""")
cur.execute("SELECT count(*) FROM analytics.county_risk_score; ")
print("\nwrite-back: county scores", cur.fetchone()[0], "| rating factors", len(rf), "| document tags", len(tags))
json.dump(summary, open(OUT / "summary.json", "w"), indent=2)
