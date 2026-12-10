import json
from pathlib import Path

import joblib
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_DIR = PROJECT_ROOT / "models"
PREPROCESSING_DIR = MODEL_DIR / "preprocessing"
CANDIDATE_DIR = MODEL_DIR / "candidates"
EVALUATION_PATH = MODEL_DIR / "evaluation" / "evaluation_results.json"
OUTPUT_DIR = MODEL_DIR / "prediction"
OUTPUT_PATH = OUTPUT_DIR / "supervised_bundle.joblib"


def save_selected_model() -> Path:
    required_paths = [
        EVALUATION_PATH,
        PREPROCESSING_DIR / "scaler.joblib",
        PREPROCESSING_DIR / "feature_columns.joblib",
    ]
    missing_paths = [path for path in required_paths if not path.exists()]
    if missing_paths:
        raise FileNotFoundError(
            f"Required model artifacts are missing: {missing_paths}"
        )

    evaluation = json.loads(EVALUATION_PATH.read_text())
    selected_name = evaluation["selected_model"]
    threshold = float(evaluation["selected_threshold"])
    if not np.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError(f"Invalid selected probability threshold: {threshold}")

    candidate_path = CANDIDATE_DIR / f"{selected_name}.joblib"
    if not candidate_path.exists():
        raise FileNotFoundError(f"Selected candidate model not found: {candidate_path}")

    candidate = joblib.load(candidate_path)
    feature_columns = joblib.load(PREPROCESSING_DIR / "feature_columns.joblib")
    if candidate["feature_columns"] != feature_columns:
        raise ValueError("Selected model feature order does not match preprocessing")

    scaler = joblib.load(PREPROCESSING_DIR / "scaler.joblib")
    if scaler.n_features_in_ != len(feature_columns):
        raise ValueError("Scaler feature count does not match the saved feature list")

    bundle = {
        "model": candidate["model"],
        "scaler": scaler,
        "feature_columns": feature_columns,
        "threshold": threshold,
        "model_name": selected_name,
        "status": "evaluation-only-not-for-production",
        "test_metrics": {
            "average_precision": evaluation["test"]["average_precision"],
            "precision": evaluation["test"]["precision"],
            "recall": evaluation["test"]["recall"],
            "f1": evaluation["test"]["f1"],
        },
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, OUTPUT_PATH)
    print(f"Saved {selected_name} bundle to {OUTPUT_PATH}")
    print("Status: evaluation-only; not ready for production use.")
    return OUTPUT_PATH


if __name__ == "__main__":
    save_selected_model()
