from pathlib import Path
from typing import TypeAlias

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression


PROJECT_ROOT = Path(__file__).resolve().parent
PREPROCESSING_DIR = PROJECT_ROOT / "models" / "preprocessing"
CANDIDATE_DIR = PROJECT_ROOT / "models" / "candidates"
DATA_PATH = PREPROCESSING_DIR / "processed_data.npz"
FEATURE_COLUMNS_PATH = PREPROCESSING_DIR / "feature_columns.joblib"
EXCLUDED_FEATURES = {"active_computers", "is_anomaly", "anomaly_type"}
CandidateModel: TypeAlias = (
    DummyClassifier | LogisticRegression | RandomForestClassifier
)


def load_training_data() -> tuple[np.ndarray, np.ndarray, list[str]]:
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Preprocessed training data not found: {DATA_PATH}. "
            "Run the preprocessing stage first."
        )
    if not FEATURE_COLUMNS_PATH.exists():
        raise FileNotFoundError(
            f"Feature list not found: {FEATURE_COLUMNS_PATH}. "
            "Run the preprocessing stage first."
        )

    with np.load(DATA_PATH, allow_pickle=False) as data:
        missing_arrays = {"X_train", "y_train"} - set(data.files)
        if missing_arrays:
            raise ValueError(
                f"Preprocessed data is missing arrays: {sorted(missing_arrays)}"
            )
        X_train = data["X_train"]
        y_train = data["y_train"]

    feature_columns = joblib.load(FEATURE_COLUMNS_PATH)
    if X_train.ndim != 2 or y_train.ndim != 1 or len(X_train) != len(y_train):
        raise ValueError("Training features and labels have incompatible shapes")
    if X_train.shape[1] != len(feature_columns):
        raise ValueError("Feature array width does not match the saved feature list")
    if not np.isfinite(X_train).all():
        raise ValueError("Training features contain non-finite values")
    if not set(np.unique(y_train)).issubset({0, 1}):
        raise ValueError("Training labels must contain only 0 and 1")
    if set(np.unique(y_train)) != {0, 1}:
        raise ValueError("Training data must contain normal and anomalous rows")
    if EXCLUDED_FEATURES.intersection(feature_columns):
        raise ValueError("Feature list contains a target or excluded feature")

    return X_train, y_train, feature_columns


def build_candidates() -> dict[str, CandidateModel]:
    return {
        "baseline": DummyClassifier(strategy="prior"),
        "logistic_regression": LogisticRegression(
            class_weight="balanced",
            max_iter=2000,
            random_state=42,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=16,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
    }


def train() -> list[Path]:
    X_train, y_train, feature_columns = load_training_data()
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)

    saved_paths = []
    for name, model in build_candidates().items():
        model.fit(X_train, y_train)
        if model.n_features_in_ != len(feature_columns):
            raise ValueError(f"{name} was fitted with an unexpected feature count")

        model_path = CANDIDATE_DIR / f"{name}.joblib"
        joblib.dump(
            {"model": model, "feature_columns": feature_columns},
            model_path,
        )
        saved_paths.append(model_path)
        print(f"Trained {name} on {len(y_train)} training rows")

    print(f"Candidate models saved to {CANDIDATE_DIR}")
    return saved_paths


if __name__ == "__main__":
    train()
