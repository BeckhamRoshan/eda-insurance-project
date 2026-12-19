"""Model training used by the data-driven module (re-uses the Part III modelling design).

M1  county diabetes prevalence regressor   (Part III Table 10)  -> rating factor
M2  high chronic-burden county classifier  (Part III Table 11)  -> underwriting triage
M3  K-means risk segment (k=4)             (Part III Table 12)  -> segment id on the score row
M4  residual anomaly flag (|z| >= 2.5)     (Part III Table 13)  -> underwriting referral rule
M5  claim-note condition tagger            (Part III Table 14)  -> lake.document_tag

All validation is 5-fold cross-validation grouped by state, as in Part III, so that
neighbouring counties never sit on both sides of a split.
"""
import warnings
import numpy as np
warnings.filterwarnings("ignore", category=FutureWarning)
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LinearRegression, LogisticRegression, RidgeCV
from sklearn.metrics import f1_score, mean_absolute_error, r2_score, roc_auc_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold, cross_val_predict, train_test_split
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MultiLabelBinarizer, StandardScaler
from sklearn.svm import SVC

RNG = 2433
FEATURES = ["smoking", "inactivity", "short_sleep", "binge", "uninsured", "checkup",
            "adult_share", "log_density", "unemployment"]
CONDITIONS = ["diabetes", "chd", "cancer", "highchol", "obesity", "copd"]
CL_FEATS = CONDITIONS + ["smoking", "inactivity", "uninsured", "short_sleep"]
NOTE_CLASSES = ["CVD", "DIAB", "TUMOR", "HLIP", "OBES", "CRD"]


def load_frame(conn) -> pd.DataFrame:
    df = pd.read_sql("""SELECT f.*, c.state_fips, s.state_code AS state_abbr, c.county_name
                        FROM analytics.mv_county_features f
                        JOIN ref.county c ON c.county_fips = f.county_fips
                        JOIN ref.state s ON s.state_fips = c.state_fips""", conn)
    for c in FEATURES[:-3] + CONDITIONS + ["adult_share", "pop_density", "unemployment", "population"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["log_density"] = np.log10(df["pop_density"].clip(lower=0.1))
    return df


def modelling_rows(df):
    return df.dropna(subset=FEATURES + CONDITIONS).reset_index(drop=True)


def burden_label(d: pd.DataFrame, threshold=None):
    z = (d[CONDITIONS] - d[CONDITIONS].mean()) / d[CONDITIONS].std()
    idx = z.mean(axis=1)
    thr = idx.quantile(0.75) if threshold is None else threshold
    return (idx >= thr).astype(int).values, float(thr)


def train_m1(d: pd.DataFrame):
    X, y, g = d[FEATURES].values, d["diabetes"].values, d["state_fips"].values
    cands = {"Linear regression": make_pipeline(StandardScaler(), LinearRegression()),
             "Ridge (CV alpha)": make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13))),
             "Gradient boosting": HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=RNG)}
    gkf, scores, preds = GroupKFold(n_splits=5), {}, {}
    for name, m in cands.items():
        p = cross_val_predict(m, X, y, cv=gkf, groups=g)
        scores[name] = {"R2": round(r2_score(y, p), 4), "MAE": round(mean_absolute_error(y, p), 4)}
        preds[name] = p
    best = max(scores, key=lambda k: scores[k]["R2"])
    model = cands[best].fit(X, y)
    res = y - preds[best]
    resid_z = (res - res.mean()) / res.std()
    return model, best, scores, preds[best], resid_z


def train_m2(d: pd.DataFrame):
    X, g = d[FEATURES].values, d["state_fips"].values
    y, thr = burden_label(d)
    cands = {"Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
             "SVM (RBF)": make_pipeline(StandardScaler(), SVC(C=1.0, probability=True, random_state=RNG))}
    gkf, scores, probs = GroupKFold(n_splits=5), {}, {}
    for name, m in cands.items():
        pr = cross_val_predict(m, X, y, cv=gkf, groups=g, method="predict_proba")[:, 1]
        pl = (pr >= 0.5).astype(int)
        scores[name] = {"ROC_AUC": round(roc_auc_score(y, pr), 4), "F1": round(f1_score(y, pl), 4),
                        "precision": round(precision_score(y, pl), 4), "recall": round(recall_score(y, pl), 4)}
        probs[name] = pr
    best = max(scores, key=lambda k: scores[k]["ROC_AUC"])
    model = cands[best].fit(X, y)
    return model, best, scores, probs[best], y, thr


def train_m3(d: pd.DataFrame, k=4):
    sc = StandardScaler().fit(d[CL_FEATS])
    km = KMeans(n_clusters=k, n_init=20, random_state=RNG).fit(sc.transform(d[CL_FEATS]))
    lab = km.labels_
    burden = (d[CONDITIONS] - d[CONDITIONS].mean()) / d[CONDITIONS].std()
    order = pd.Series(burden.mean(axis=1).values).groupby(lab).mean().sort_values().index
    remap = {old: new for new, old in enumerate(order)}          # 0 = lowest burden ... 3 = highest
    return np.array([remap[x] for x in lab])


def calibration_by_group(d: pd.DataFrame, pred, groups: pd.Series):
    """Mean prediction error (pp) by group: used by the fairness gate."""
    err = pd.Series(pred - d["diabetes"].values)
    return err.groupby(groups.values).mean().round(3).to_dict()


def train_m5(notes: pd.DataFrame):
    """notes: columns note_text, conds (list of condition codes from coded diagnoses)."""
    mlb = MultiLabelBinarizer(classes=NOTE_CLASSES)
    Y = mlb.fit_transform(notes.conds)
    tr, te = train_test_split(np.arange(len(notes)), test_size=0.25, random_state=RNG)
    vec = TfidfVectorizer(ngram_range=(1, 3), min_df=2, sublinear_tf=True)
    Xt = vec.fit_transform(notes.note_text)
    clf = OneVsRestClassifier(LogisticRegression(max_iter=2000, C=4.0)).fit(Xt[tr], Y[tr])
    micro = f1_score(Y[te], (clf.predict_proba(Xt[te]) >= 0.5).astype(int), average="micro")
    return (vec, clf, mlb), round(float(micro), 4), (tr, te, Y)


def m5_score(bundle, notes, idx, Y):
    vec, clf, mlb = bundle
    P = clf.predict_proba(vec.transform(notes.note_text.values[idx]))
    return round(float(f1_score(Y[idx], (P >= 0.5).astype(int), average="micro")), 4)
