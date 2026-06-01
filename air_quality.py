# =======================================
# AIR QUALITY MEASUREMENT - ML MODEL
# =======================================

import os
import sys
import argparse
import warnings
import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.model_selection import (
    train_test_split,
    StratifiedKFold,
    cross_val_score,
)
from sklearn.preprocessing import LabelEncoder
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    accuracy_score,
    balanced_accuracy_score,
)

warnings.filterwarnings("ignore", category=FutureWarning)

# Fix Windows console encoding
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ─────────────────────────────────────────────────────────────────────
# PATHS
# ─────────────────────────────────────────────────────────────────────
_HERE     = os.path.dirname(os.path.abspath(__file__))
DATA_DIR  = os.path.join(_HERE, "data")
MODEL_PATH = os.path.join(_HERE, "air_quality_model.pkl")

def _find_csv() -> str:
    """Check ./data/ folder first, then ~/Downloads/"""
    if os.path.exists(DATA_DIR):
        for f in sorted(os.listdir(DATA_DIR)):
            if f.lower().endswith(".csv"):
                return os.path.join(DATA_DIR, f)
    return os.path.join(os.path.expanduser("~"), "Downloads",
                        "GlobalWeatherRepository.csv")

DEFAULT_CSV = _find_csv()

parser = argparse.ArgumentParser(description="Air Quality ML — Improved Model")
parser.add_argument("--data",     type=str, default=DEFAULT_CSV)
parser.add_argument("--no-save",  action="store_true")
parser.add_argument("--no-plots", action="store_true",
                    help="Skip matplotlib visualisations")
parser.add_argument("--compare",  action="store_true",
                    help="Also train baseline RF model to show improvement")
args, _ = parser.parse_known_args()

if not os.path.exists(args.data):
    print(f"Dataset not found: {args.data}")
    print("  Put your CSV in the data/ folder or use --data <path>")
    raise SystemExit(1)

# ─────────────────────────────────────────────────────────────────────
# STEP 1: Load & Clean
# ─────────────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("  Air Quality ML Model — Loading Data")
print("="*60)

df = pd.read_csv(args.data)
print(f"\nLoaded: {len(df):,} rows, {len(df.columns)} columns")

DROP_COLS = [
    "location_name", "timezone", "last_updated",
    "sunrise", "sunset", "moonrise", "moonset",
    "moon_phase", "moon_illumination",
    "condition_text", "wind_direction",           # text columns
    "temperature_fahrenheit", "feels_like_fahrenheit",  # duplicate units
    "visibility_miles", "pressure_in", "precip_in",     # duplicate units
    "wind_mph", "gust_mph",                             # duplicate units
    "last_updated_epoch",
]
df = df.drop(columns=[c for c in DROP_COLS if c in df.columns], errors="ignore")

# Coerce all remaining columns to numeric where possible
for col in df.columns:
    if col != "country":
        try:
            df[col] = pd.to_numeric(df[col])
        except (ValueError, TypeError):
            pass

# ─────────────────────────────────────────────────────────────────────
# STEP 2: Pick AQI column & categorise
# ─────────────────────────────────────────────────────────────────────
AQI_PREFERENCE = [
    "air_quality_us-epa-index",
    "air_quality_gb-defra-index",
    "air_quality_PM2.5",
]
aqi_col = next((c for c in AQI_PREFERENCE if c in df.columns), None)
if aqi_col is None:
    print("No AQI column found.")
    raise SystemExit(1)

print(f"AQI column: {aqi_col}")

def categorize_aqi(value: float, column: str) -> str:
    if "us-epa-index" in column:
        return {1:"Good", 2:"Moderate",
                3:"Unhealthy for Sensitive Groups",
                4:"Unhealthy", 5:"Very Unhealthy",
                6:"Hazardous"}.get(int(value), "Unknown")
    elif "gb-defra-index" in column:
        v = int(value)
        if v <= 3:   return "Low"
        elif v <= 6: return "Moderate"
        elif v <= 9: return "High"
        else:        return "Very High"
    else:
        if value <= 12.0:    return "Good"
        elif value <= 35.4:  return "Moderate"
        elif value <= 55.4:  return "Unhealthy for Sensitive Groups"
        elif value <= 150.4: return "Unhealthy"
        elif value <= 250.4: return "Very Unhealthy"
        else:                return "Hazardous"

df = df.dropna(subset=[aqi_col]).reset_index(drop=True)
df["Category"] = df[aqi_col].apply(lambda v: categorize_aqi(v, aqi_col))
df = df[df["Category"] != "Unknown"].reset_index(drop=True)

print("\nCategory distribution:")
print(df["Category"].value_counts().to_string())

# ─────────────────────────────────────────────────────────────────────
# STEP 3: Feature Engineering
# ─────────────────────────────────────────────────────────────────────
le_country = LabelEncoder()
df["country_enc"] = le_country.fit_transform(df["country"].astype(str))

# ── POLLUTANT features (KEY to high accuracy) ─────────────────────
POLLUTANT_FEATURES = [
    "air_quality_Carbon_Monoxide",
    "air_quality_Ozone",
    "air_quality_Nitrogen_dioxide",
    "air_quality_Sulphur_dioxide",
    "air_quality_PM2.5",
    "air_quality_PM10",
]

# ── WEATHER features ──────────────────────────────────────────────
WEATHER_FEATURES = [
    "temperature_celsius", "humidity", "wind_kph", "wind_degree",
    "pressure_mb", "precip_mm", "cloud", "feels_like_celsius",
    "visibility_km", "uv_index", "gust_kph",
]

# ── GEOGRAPHIC features ───────────────────────────────────────────
GEO_FEATURES = ["latitude", "longitude"]

# Build final feature list from what actually exists in dataset
# Exclude the target column and other AQI indices to avoid data leakage
EXCLUDE = {aqi_col, "air_quality_gb-defra-index", "air_quality_us-epa-index"}
ALL_CANDIDATES = POLLUTANT_FEATURES + WEATHER_FEATURES + GEO_FEATURES + ["country_enc"]
feature_cols = [f for f in ALL_CANDIDATES if f in df.columns and f not in EXCLUDE]

# Count how many pollutant features we got
n_pollutants = sum(1 for f in feature_cols if f in POLLUTANT_FEATURES)
n_weather    = sum(1 for f in feature_cols if f in WEATHER_FEATURES)

print(f"\nFeatures: {len(feature_cols)} total")
print(f"  Pollutants : {n_pollutants}  <- biggest accuracy driver")
print(f"  Weather    : {n_weather}")
print(f"  Geographic : {sum(1 for f in feature_cols if f in GEO_FEATURES)}")
print(f"  Encoded    : country_enc\n")

X = df[feature_cols].copy()
y = df["Category"].copy()

# ─────────────────────────────────────────────────────────────────────
# STEP 4: Train / Test Split
# ─────────────────────────────────────────────────────────────────────
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)
print(f"Training: {len(X_train):,}   Testing: {len(X_test):,}")

# ─────────────────────────────────────────────────────────────────────
# STEP 5 (optional): Baseline RandomForest for comparison
# ─────────────────────────────────────────────────────────────────────
if args.compare:
    print("\n--- Baseline (Weather-only RandomForest) ---")
    weather_only = [f for f in WEATHER_FEATURES if f in df.columns] + ["country_enc"]
    base_pipe = Pipeline([
        ("imp", SimpleImputer(strategy="median")),
        ("clf", RandomForestClassifier(n_estimators=100, class_weight="balanced",
                                       random_state=42, n_jobs=-1)),
    ])
    base_pipe.fit(X_train[weather_only], y_train)
    base_pred = base_pipe.predict(X_test[weather_only])
    base_acc  = accuracy_score(y_test, base_pred)
    print(f"Baseline accuracy (weather only): {base_acc:.4f}")

# ─────────────────────────────────────────────────────────────────────
# STEP 6: Improved Model — HistGradientBoostingClassifier
# ─────────────────────────────────────────────────────────────────────
print("\n--- Improved Model: HistGradientBoostingClassifier + all features ---")

# HistGBT handles NaN natively → NO SimpleImputer needed
# Early stopping prevents overfitting automatically
model = HistGradientBoostingClassifier(
    max_iter          = 400,         # max boosting rounds
    learning_rate     = 0.08,        # smaller lr = better generalisation
    max_depth         = 8,           # tree depth
    min_samples_leaf  = 20,          # min samples per leaf (regularisation)
    class_weight      = "balanced",  # correct for 118:1 imbalance
    early_stopping    = True,        # stop when validation score plateaus
    validation_fraction = 0.1,       # 10% of training for early stopping
    n_iter_no_change  = 30,          # patience before stopping
    random_state      = 42,
    verbose           = 1,
)

model.fit(X_train, y_train)
y_pred = model.predict(X_test)

acc     = accuracy_score(y_test, y_pred)
bal_acc = balanced_accuracy_score(y_test, y_pred)

print(f"\nTest Accuracy         : {acc:.4f}  ({acc*100:.1f}%)")
print(f"Balanced Accuracy     : {bal_acc:.4f}  (accounts for class imbalance)")

if args.compare:
    print(f"\nImprovement over baseline: +{(acc - base_acc)*100:.1f}%")

print("\nClassification Report:")
print(classification_report(y_test, y_pred))

# ─────────────────────────────────────────────────────────────────────
# STEP 7: Cross-Validation (StratifiedKFold)
# ─────────────────────────────────────────────────────────────────────
print("Running 3-fold cross-validation (this may take a minute)...")
skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
cv_scores = cross_val_score(model, X_train, y_train,
                             cv=skf, scoring="accuracy", n_jobs=-1)
print(f"CV Accuracy: {cv_scores.mean():.4f} +/- {cv_scores.std():.4f}")
print(f"CV Scores  : {[round(s, 4) for s in cv_scores]}\n")

# ─────────────────────────────────────────────────────────────────────
# STEP 8: Feature Importance
# ─────────────────────────────────────────────────────────────────────
feat_imp = pd.Series(model.feature_importances_, index=feature_cols).sort_values(ascending=False)
print("Top 10 Feature Importances:")
print(feat_imp.head(10).to_string(), "\n")

# ─────────────────────────────────────────────────────────────────────
# STEP 9: Save Model
# ─────────────────────────────────────────────────────────────────────
if not args.no_save:
    joblib.dump(
        {
            "pipeline"   : model,          # single model, no pipeline wrapper
            "features"   : feature_cols,
            "le_country" : le_country,
            "aqi_col"    : aqi_col,
        },
        MODEL_PATH,
    )
    print(f"Model saved: {MODEL_PATH}")

# ─────────────────────────────────────────────────────────────────────
# STEP 10: Update app.py loader compatibility
#   app.py calls pipeline.predict() and pipeline.predict_proba()
#   HistGBT has both — works fine with existing app.py
# ─────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────
# STEP 11: Visualisations
# ─────────────────────────────────────────────────────────────────────
if not args.no_plots:

    # 11a — Category distribution
    plt.figure(figsize=(9, 5))
    order = df["Category"].value_counts().index.tolist()
    palette = {
        "Good": "#16a34a", "Moderate": "#d97706",
        "Unhealthy for Sensitive Groups": "#ea580c",
        "Unhealthy": "#dc2626", "Very Unhealthy": "#7c3aed",
        "Hazardous": "#991b1b",
        "Low": "#16a34a", "High": "#ea580c", "Very High": "#dc2626",
    }
    colors = [palette.get(c, "#64748b") for c in order]
    ax = df["Category"].value_counts()[order].plot(
        kind="bar", color=colors, figsize=(9, 5), edgecolor="white"
    )
    ax.set_title("Air Quality Category Distribution", fontsize=14, fontweight="bold")
    ax.set_xlabel("Category"); ax.set_ylabel("Count")
    plt.xticks(rotation=30, ha="right"); plt.tight_layout(); plt.show()

    # 11b — Confusion Matrix
    labels = sorted(y.unique())
    cm = confusion_matrix(y_test, y_pred, labels=labels)
    plt.figure(figsize=(9, 7))
    sns.heatmap(cm, annot=True, fmt="d", cmap="Blues",
                xticklabels=labels, yticklabels=labels)
    plt.title(f"Confusion Matrix  (Accuracy: {acc:.2%})", fontsize=13, fontweight="bold")
    plt.xlabel("Predicted"); plt.ylabel("Actual")
    plt.tight_layout(); plt.show()

    # 11c — Feature Importances (top 15)
    top_n = feat_imp.head(15)
    colors_fi = ["#4f6ef7" if f in POLLUTANT_FEATURES else
                 "#16a34a" if f in GEO_FEATURES else "#64748b"
                 for f in top_n.index]
    plt.figure(figsize=(10, 6))
    bars = plt.bar(top_n.index, top_n.values, color=colors_fi, edgecolor="white")
    plt.title("Feature Importances — Top 15\n(Blue = Pollutant  |  Green = Geographic  |  Gray = Weather)",
              fontsize=12, fontweight="bold")
    plt.ylabel("Importance"); plt.xticks(rotation=40, ha="right")
    plt.tight_layout(); plt.show()

    # 11d — Per-class precision/recall bar chart
    from sklearn.metrics import precision_recall_fscore_support
    cats   = sorted(y.unique())
    prec, rec, f1, _ = precision_recall_fscore_support(y_test, y_pred,
                                                        labels=cats, zero_division=0)
    x      = np.arange(len(cats))
    width  = 0.28
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(x - width, prec, width, label="Precision", color="#4f6ef7")
    ax.bar(x,          rec,  width, label="Recall",    color="#16a34a")
    ax.bar(x + width,  f1,   width, label="F1-score",  color="#d97706")
    ax.set_xticks(x); ax.set_xticklabels(cats, rotation=25, ha="right")
    ax.set_ylim(0, 1.05); ax.set_ylabel("Score"); ax.legend()
    ax.set_title("Per-Class Precision / Recall / F1", fontsize=12, fontweight="bold")
    plt.tight_layout(); plt.show()

# ─────────────────────────────────────────────────────────────────────
# STEP 12: Interactive Country Lookup
# ─────────────────────────────────────────────────────────────────────
DISPLAY_COLS = ([aqi_col, "Category", "temperature_celsius",
                 "humidity", "wind_kph"] +
                [f for f in POLLUTANT_FEATURES if f in df.columns][:2])
display_cols = [c for c in DISPLAY_COLS if c in df.columns]

print("\n" + "="*55)
print("  Air Quality Country Lookup  (type 'exit' to quit)")
print("="*55)

while True:
    user_input = input("\nCountry name: ").strip()
    if not user_input:
        continue
    if user_input.lower() in ("exit", "quit", "q"):
        print("Stay safe!")
        break
    if user_input.lower() == "list":
        print(", ".join(sorted(df["country"].dropna().unique())))
        continue

    matches = df[df["country"].str.lower() == user_input.lower()]
    if matches.empty:
        suggestions = [c for c in df["country"].unique()
                       if user_input.lower() in c.lower()][:6]
        print(f"No data for '{user_input}'.")
        if suggestions:
            print(f"  Did you mean: {', '.join(suggestions)}?")
        continue

    avg_aqi      = matches[aqi_col].mean()
    dominant_cat = matches["Category"].mode()[0]

    print(f"\n{'='*45}")
    print(f"  {user_input}")
    print(f"  Records: {len(matches):,} | Avg AQI: {avg_aqi:.2f}")
    print(f"  Dominant: {dominant_cat}")
    print(f"{'='*45}")

    print("\nCategory breakdown:")
    print(matches["Category"].value_counts().to_string())

    print(f"\nSample data (first 5 rows):")
    print(matches[display_cols].head(5).to_string(index=False))

    # ML Prediction from current data
    sample = matches[feature_cols].median().to_frame().T
    predicted_cat = model.predict(sample)[0]
    proba         = model.predict_proba(sample)[0]
    proba_df      = pd.Series(proba, index=model.classes_).sort_values(ascending=False)

    print(f"\nML Predicted Category : {predicted_cat}")
    print("Confidence Scores:")
    for cat, prob in proba_df.items():
        bar = "█" * int(prob * 30)
        star = " <-- predicted" if cat == predicted_cat else ""
        print(f"  {cat:<35} {prob:5.1%}  {bar}{star}")
