from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

# 1. Paths
BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_PATH = BASE_DIR / "dataset" / "campuspulse_cleaned.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "campuspulse_rf_model.joblib"

MODEL_DIR.mkdir(parents=True, exist_ok=True)

# 2. Load cleaned & labeled dataset
df = pd.read_csv(CLEAN_PATH)
X = df.drop(columns=["is_anomaly"])
y = df["is_anomaly"]

# 3. Stratified 80/20 train-test split (keeps exact anomaly ratio in both sets)
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, random_state=42, stratify=y
)

# 4. Train Random Forest Classifier
model = RandomForestClassifier(
    n_estimators=100,
    class_weight="balanced",
    random_state=42,
    n_jobs=-1,
)
model.fit(X_train, y_train)

# 5. Evaluate on unseen 20% test data
y_pred = model.predict(X_test)
print("=== CONFUSION MATRIX ===")
print(confusion_matrix(y_test, y_pred))

print("\n=== CLASSIFICATION REPORT ===")
print(classification_report(y_test, y_pred, target_names=["Normal (0)", "Anomaly (1)"]))

# 6. Check which features mattered most
importances = pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False)
print("=== TOP FEATURES ===")
print(importances.round(4))

# 7. Save trained model + exact feature column order
artifact = {
    "model": model,
    "feature_columns": list(X.columns),
}
joblib.dump(artifact, MODEL_PATH)
print(f"\nSaved trained model to: {MODEL_PATH}")