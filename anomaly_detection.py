import json
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)


PROJECT_ROOT = Path(__file__).resolve().parent
PREPROCESSING_DIR = PROJECT_ROOT / "models" / "preprocessing"
OUTPUT_DIR = PROJECT_ROOT / "models" / "anomaly_detection"
DATA_PATH = PREPROCESSING_DIR / "processed_data.npz"
FEATURE_COLUMNS_PATH = PREPROCESSING_DIR / "feature_columns.joblib"
METADATA_PATH = PREPROCESSING_DIR / "evaluation_metadata.csv"
EXCLUDED_FEATURES = {"active_computers", "is_anomaly", "anomaly_type"}


def load_split(split: str) -> tuple[np.ndarray, np.ndarray]:
    with np.load(DATA_PATH, allow_pickle=False) as data:
        feature_key = f"X_{split}"
        label_key = f"y_{split}"
        missing_arrays = {feature_key, label_key} - set(data.files)
        if missing_arrays:
            raise ValueError(
                f"Preprocessed data is missing arrays: {sorted(missing_arrays)}"
            )
        features = data[feature_key]
        labels = data[label_key]

    if features.ndim != 2 or labels.ndim != 1 or len(features) != len(labels):
        raise ValueError(f"{split} features and labels have incompatible shapes")
    if not np.isfinite(features).all():
        raise ValueError(f"{split} features contain non-finite values")
    if set(np.unique(labels)) != {0, 1}:
        raise ValueError(f"{split} labels must contain both 0 and 1")
    return features, labels


def anomaly_scores(model: IsolationForest, features: np.ndarray) -> np.ndarray:
    scores = -model.decision_function(features)
    if not np.isfinite(scores).all():
        raise ValueError("Anomaly detector returned non-finite scores")
    return scores


def select_f1_threshold(labels: np.ndarray, scores: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    if thresholds.size == 0:
        raise ValueError("Cannot select a threshold without validation scores")
    f1_scores = (
        2 * precision[:-1] * recall[:-1]
        / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    )
    return float(thresholds[int(np.argmax(f1_scores))])


def score_metrics(
    labels: np.ndarray,
    scores: np.ndarray,
    threshold: float,
) -> dict[str, object]:
    predictions = (scores >= threshold).astype(int)
    return {
        "threshold": threshold,
        "average_precision": float(average_precision_score(labels, scores)),
        "roc_auc": float(roc_auc_score(labels, scores)),
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "f1": float(f1_score(labels, predictions, zero_division=0)),
        "confusion_matrix": confusion_matrix(
            labels,
            predictions,
            labels=[0, 1],
        ).tolist(),
    }


def run_anomaly_detection() -> dict[str, object]:
    if not DATA_PATH.exists() or not FEATURE_COLUMNS_PATH.exists():
        raise FileNotFoundError("Run preprocessing before anomaly detection")

    feature_columns = joblib.load(FEATURE_COLUMNS_PATH)
    if EXCLUDED_FEATURES.intersection(feature_columns):
        raise ValueError("Feature list contains a target or excluded feature")

    X_train, y_train = load_split("train")
    if X_train.shape[1] != len(feature_columns):
        raise ValueError("Training feature width does not match the saved feature list")
    normal_training_features = X_train[y_train == 0]
    if len(normal_training_features) == 0:
        raise ValueError("Training data has no normal rows to fit the detector")

    detector = IsolationForest(
        n_estimators=300,
        contamination="auto",
        random_state=42,
        n_jobs=-1,
    )
    detector.fit(normal_training_features)

    X_validation, y_validation = load_split("validation")
    validation_scores = anomaly_scores(detector, X_validation)
    threshold = select_f1_threshold(y_validation, validation_scores)
    validation_metrics = score_metrics(y_validation, validation_scores, threshold)

    X_test, y_test = load_split("test")
    test_scores = anomaly_scores(detector, X_test)
    test_predictions = (test_scores >= threshold).astype(int)
    test_metrics = score_metrics(y_test, test_scores, threshold)

    metadata = pd.read_csv(METADATA_PATH)
    test_metadata = metadata.loc[metadata["split"].eq("test")].reset_index(drop=True)
    if len(test_metadata) != len(y_test):
        raise ValueError("Test metadata row count does not match test labels")
    if not np.array_equal(test_metadata["is_anomaly"].to_numpy(), y_test):
        raise ValueError("Test metadata labels do not match test labels")

    anomaly_rows = test_metadata["is_anomaly"].eq(1).to_numpy()
    anomaly_types = test_metadata.loc[anomaly_rows, "anomaly_type"].to_numpy()
    anomaly_predictions = test_predictions[anomaly_rows]
    type_recall = {}
    for anomaly_type in sorted(set(anomaly_types)):
        type_mask = anomaly_types == anomaly_type
        type_recall[str(anomaly_type)] = {
            "support": int(type_mask.sum()),
            "detected": int(anomaly_predictions[type_mask].sum()),
            "recall": float(anomaly_predictions[type_mask].mean()),
        }
    test_metrics["anomaly_type_recall"] = type_recall

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": detector,
        "feature_columns": feature_columns,
        "threshold": threshold,
        "score_definition": "negative IsolationForest decision_function",
    }
    joblib.dump(bundle, OUTPUT_DIR / "isolation_forest.joblib")

    result = {
        "fit_rows": int(len(normal_training_features)),
        "fit_data": "normal training rows only",
        "threshold_method": "maximum validation F1",
        "validation": validation_metrics,
        "test": test_metrics,
    }
    with (OUTPUT_DIR / "evaluation_results.json").open("w") as file:
        json.dump(result, file, indent=2, allow_nan=False)

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.hist(
        test_scores[y_test == 0],
        bins=40,
        density=True,
        alpha=0.65,
        label="Normal",
    )
    axis.hist(
        test_scores[y_test == 1],
        bins=20,
        density=True,
        alpha=0.65,
        label="Anomaly",
    )
    axis.axvline(threshold, color="black", linestyle="--", label="Selected threshold")
    axis.set(
        title="Isolation Forest Test Score Distribution",
        xlabel="Anomaly score (higher means more anomalous)",
        ylabel="Density",
    )
    axis.legend()
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "test_score_distribution.png", dpi=150)
    plt.close(figure)

    print(f"Fitted Isolation Forest on {len(normal_training_features)} normal rows")
    print(f"Validation threshold selected by F1: {threshold:.6f}")
    print(
        f"Test: AP={test_metrics['average_precision']:.4f}, "
        f"ROC-AUC={test_metrics['roc_auc']:.4f}, "
        f"precision={test_metrics['precision']:.4f}, "
        f"recall={test_metrics['recall']:.4f}, "
        f"F1={test_metrics['f1']:.4f}"
    )
    print("Test recall by anomaly type:", type_recall)
    print(f"Anomaly detector and results saved to {OUTPUT_DIR}")
    return result


if __name__ == "__main__":
    run_anomaly_detection()
