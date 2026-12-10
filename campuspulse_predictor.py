from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from EDA.feature_engineering import FEATURE_COLUMNS, engineer_features


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = (
    PROJECT_ROOT / "models" / "prediction" / "supervised_bundle.joblib"
)
EXCLUDED_FEATURES = {"active_computers", "is_anomaly", "anomaly_type"}


class ProbabilityModel(Protocol):
    classes_: np.ndarray
    n_features_in_: int

    def predict_proba(self, features: np.ndarray) -> np.ndarray: ...


class CampusPulsePredictor:
    def __init__(
        self,
        model_path: Path = DEFAULT_MODEL_PATH,
        allow_experimental: bool = False,
    ) -> None:
        if not model_path.exists():
            raise FileNotFoundError(f"Model bundle not found: {model_path}")

        bundle = joblib.load(model_path)
        required_fields = {
            "model",
            "scaler",
            "feature_columns",
            "threshold",
            "model_name",
            "status",
        }
        missing_fields = required_fields - set(bundle)
        if missing_fields:
            raise ValueError(
                f"Model bundle is missing fields: {sorted(missing_fields)}"
            )

        self.status = str(bundle["status"])
        if self.status != "production" and not allow_experimental:
            raise RuntimeError(
                f"Model status is {self.status!r}; pass allow_experimental=True "
                "only for offline testing. This model is not production-ready."
            )

        self.feature_columns = bundle["feature_columns"]
        if self.feature_columns != FEATURE_COLUMNS:
            raise ValueError("Model feature order does not match feature engineering")
        if EXCLUDED_FEATURES.intersection(self.feature_columns):
            raise ValueError("Model feature list contains a target or excluded feature")

        self.threshold = float(bundle["threshold"])
        if not np.isfinite(self.threshold) or not 0 <= self.threshold <= 1:
            raise ValueError(f"Invalid anomaly threshold: {self.threshold}")

        self.model_name = str(bundle["model_name"])
        self.model: ProbabilityModel = bundle["model"]
        self.scaler = bundle["scaler"]
        if not isinstance(self.scaler, StandardScaler):
            raise TypeError("Model bundle scaler must be a fitted StandardScaler")
        if self.scaler.n_features_in_ != len(self.feature_columns):
            raise ValueError(
                "Scaler feature count does not match the model feature list"
            )
        if self.model.n_features_in_ != len(self.feature_columns):
            raise ValueError(
                "Model feature count does not match the model feature list"
            )

        anomaly_indices = np.flatnonzero(np.asarray(self.model.classes_) == 1)
        if anomaly_indices.size != 1:
            raise ValueError("Model does not expose an anomaly probability")
        self.anomaly_index = int(anomaly_indices[0])

    def predict_batch(self, readings: pd.DataFrame) -> pd.DataFrame:
        if readings.empty:
            raise ValueError("At least one meter reading is required")

        features = engineer_features(readings)
        if list(features.columns) != self.feature_columns:
            raise ValueError(
                "Input features do not match the saved model feature order"
            )

        scaled_features = self.scaler.transform(features)
        probabilities = np.asarray(
            self.model.predict_proba(scaled_features)[:, self.anomaly_index]
        )
        if (
            not np.isfinite(probabilities).all()
            or ((probabilities < 0) | (probabilities > 1)).any()
        ):
            raise ValueError("Model returned invalid anomaly probabilities")

        return pd.DataFrame(
            {
                "timestamp": pd.to_datetime(readings["timestamp"], errors="raise"),
                "anomaly_probability": probabilities,
                "predicted_is_anomaly": (probabilities >= self.threshold).astype(int),
            }
        )

    def predict_one(self, reading: Mapping[str, object]) -> dict[str, object]:
        result = self.predict_batch(pd.DataFrame([dict(reading)])).iloc[0]
        return {
            "timestamp": result["timestamp"].isoformat(),
            "anomaly_probability": float(result["anomaly_probability"]),
            "predicted_is_anomaly": bool(result["predicted_is_anomaly"]),
            "threshold": self.threshold,
            "model_name": self.model_name,
            "model_status": self.status,
        }
