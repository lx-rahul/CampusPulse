import json
from pathlib import Path
from typing import Protocol

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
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
CANDIDATE_DIR = PROJECT_ROOT / "models" / "candidates"
OUTPUT_DIR = PROJECT_ROOT / "models" / "evaluation"
DATA_PATH = PREPROCESSING_DIR / "processed_data.npz"
FEATURE_COLUMNS_PATH = PREPROCESSING_DIR / "feature_columns.joblib"
METADATA_PATH = PREPROCESSING_DIR / "evaluation_metadata.csv"
CANDIDATE_NAMES = ("baseline", "logistic_regression", "random_forest")
EXCLUDED_FEATURES = {"active_computers", "is_anomaly", "anomaly_type"}


class ProbabilityModel(Protocol):
    classes_: np.ndarray

    def predict_proba(self, features: np.ndarray) -> np.ndarray: ...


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


def load_candidates(feature_columns: list[str]) -> dict[str, ProbabilityModel]:
    candidates = {}
    for name in CANDIDATE_NAMES:
        model_path = CANDIDATE_DIR / f"{name}.joblib"
        if not model_path.exists():
            raise FileNotFoundError(
                f"Candidate model not found: {model_path}. "
                "Run the model development stage first."
            )
        bundle = joblib.load(model_path)
        if bundle["feature_columns"] != feature_columns:
            raise ValueError(f"{name} feature order does not match preprocessing")
        candidates[name] = bundle["model"]
    return candidates


def anomaly_probabilities(
    model: ProbabilityModel,
    features: np.ndarray,
) -> np.ndarray:
    classes = np.asarray(model.classes_)
    anomaly_indices = np.flatnonzero(classes == 1)
    if anomaly_indices.size != 1:
        raise ValueError("Candidate model does not expose an anomaly probability")

    probabilities = np.asarray(model.predict_proba(features))
    if probabilities.ndim != 2 or probabilities.shape[1] != len(classes):
        raise ValueError("Candidate model returned an invalid probability matrix")
    scores = probabilities[:, anomaly_indices[0]]
    if not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
        raise ValueError("Candidate model returned invalid anomaly probabilities")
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


def threshold_metrics(
    labels: np.ndarray,
    scores: np.ndarray,
    threshold: float,
) -> dict[str, object]:
    predictions = (scores >= threshold).astype(int)
    return {
        "threshold": threshold,
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "f1": float(f1_score(labels, predictions, zero_division=0)),
        "confusion_matrix": confusion_matrix(
            labels,
            predictions,
            labels=[0, 1],
        ).tolist(),
    }


def run_evaluation() -> dict[str, object]:
    if not DATA_PATH.exists() or not FEATURE_COLUMNS_PATH.exists():
        raise FileNotFoundError("Run preprocessing before evaluating models")

    feature_columns = joblib.load(FEATURE_COLUMNS_PATH)
    if EXCLUDED_FEATURES.intersection(feature_columns):
        raise ValueError("Feature list contains a target or excluded feature")

    validation_features, validation_labels = load_split("validation")
    candidates = load_candidates(feature_columns)
    validation_results = {}
    validation_scores = {}

    for name, model in candidates.items():
        scores = anomaly_probabilities(model, validation_features)
        threshold = select_f1_threshold(validation_labels, scores)
        metrics = threshold_metrics(validation_labels, scores, threshold)
        metrics["average_precision"] = float(
            average_precision_score(validation_labels, scores)
        )
        metrics["roc_auc"] = float(roc_auc_score(validation_labels, scores))
        validation_results[name] = metrics
        validation_scores[name] = scores

    selected_name = max(
        validation_results,
        key=lambda name: validation_results[name]["average_precision"],
    )
    selected_threshold = validation_results[selected_name]["threshold"]

    test_features, test_labels = load_split("test")
    test_scores = anomaly_probabilities(candidates[selected_name], test_features)
    test_predictions = (test_scores >= selected_threshold).astype(int)
    test_results = threshold_metrics(test_labels, test_scores, selected_threshold)
    test_results["average_precision"] = float(
        average_precision_score(test_labels, test_scores)
    )
    test_results["roc_auc"] = float(roc_auc_score(test_labels, test_scores))

    metadata = pd.read_csv(METADATA_PATH)
    test_metadata = metadata.loc[metadata["split"].eq("test")].reset_index(drop=True)
    if len(test_metadata) != len(test_labels):
        raise ValueError("Test metadata row count does not match the test labels")
    if not np.array_equal(test_metadata["is_anomaly"].to_numpy(), test_labels):
        raise ValueError("Test metadata labels do not match the test split")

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
    test_results["anomaly_type_recall"] = type_recall

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    comparison = pd.DataFrame.from_dict(validation_results, orient="index")
    comparison.index.name = "model"
    comparison.to_csv(OUTPUT_DIR / "validation_comparison.csv")

    result = {
        "selection_metric": "validation average precision",
        "selected_model": selected_name,
        "selected_threshold": selected_threshold,
        "validation": validation_results,
        "test": test_results,
    }
    with (OUTPUT_DIR / "evaluation_results.json").open("w") as file:
        json.dump(result, file, indent=2, allow_nan=False)

    figure, axis = plt.subplots(figsize=(8, 6))
    for name, scores in validation_scores.items():
        precision, recall, _ = precision_recall_curve(validation_labels, scores)
        average_precision = validation_results[name]["average_precision"]
        axis.plot(
            recall,
            precision,
            label=f"{name} (AP={average_precision:.3f})",
        )
    axis.axhline(
        validation_labels.mean(),
        color="gray",
        linestyle="--",
        label="Positive-class prevalence",
    )
    axis.set(
        title="Validation Precision-Recall Curves",
        xlabel="Recall",
        ylabel="Precision",
        xlim=(0, 1),
        ylim=(0, 1.02),
    )
    axis.legend()
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "precision_recall_comparison.png", dpi=150)
    plt.close(figure)

    for name, metrics in validation_results.items():
        print(
            f"{name}: AP={metrics['average_precision']:.4f}, "
            f"ROC-AUC={metrics['roc_auc']:.4f}, "
            f"F1={metrics['f1']:.4f} at threshold={metrics['threshold']:.6f}"
        )
    print(f"Selected by validation average precision: {selected_name}")
    print(
        f"Held-out test: AP={test_results['average_precision']:.4f}, "
        f"ROC-AUC={test_results['roc_auc']:.4f}, "
        f"precision={test_results['precision']:.4f}, "
        f"recall={test_results['recall']:.4f}, "
        f"F1={test_results['f1']:.4f}"
    )
    print("Test recall by anomaly type:", type_recall)
    print(f"Evaluation outputs saved to {OUTPUT_DIR}")
    return result


if __name__ == "__main__":
    run_evaluation()
