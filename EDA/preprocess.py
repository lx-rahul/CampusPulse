from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from .feature_engineering import FEATURE_COLUMNS, METER_FEATURES, engineer_features


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "Dataset" / "cp_dataset.csv"
OUTPUT_DIR = PROJECT_ROOT / "models" / "preprocessing"

TARGET_COLUMN = "is_anomaly"
ANALYSIS_COLUMN = "anomaly_type"
REQUIRED_COLUMNS = [
    "timestamp",
    *METER_FEATURES,
    TARGET_COLUMN,
    ANALYSIS_COLUMN,
]


def load_data(data_path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(data_path)
    missing_columns = sorted(set(REQUIRED_COLUMNS) - set(df.columns))
    if missing_columns:
        raise ValueError(f"Dataset is missing required columns: {missing_columns}")

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    invalid_timestamps = int(df["timestamp"].isna().sum())
    if invalid_timestamps:
        raise ValueError(f"Dataset contains {invalid_timestamps} invalid timestamps")

    duplicated_timestamps = int(df["timestamp"].duplicated().sum())
    if duplicated_timestamps:
        raise ValueError(
            f"Dataset contains {duplicated_timestamps} duplicate timestamps"
        )

    data_columns = METER_FEATURES + [TARGET_COLUMN]
    missing_values = df[REQUIRED_COLUMNS].isna().sum()
    missing_values = missing_values[missing_values > 0]
    if not missing_values.empty:
        raise ValueError(
            f"Dataset contains missing values: {missing_values.to_dict()}"
        )

    non_numeric_columns = [
        column
        for column in data_columns
        if not pd.api.types.is_numeric_dtype(df[column])
    ]
    if non_numeric_columns:
        raise ValueError(f"Expected numeric columns: {non_numeric_columns}")

    non_finite_columns = [
        column
        for column in data_columns
        if not np.isfinite(df[column].to_numpy(dtype=float)).all()
    ]
    if non_finite_columns:
        raise ValueError(f"Dataset contains non-finite values: {non_finite_columns}")

    labels = set(df[TARGET_COLUMN].unique())
    if not labels.issubset({0, 1}):
        raise ValueError(f"{TARGET_COLUMN} must contain only 0 and 1; found {labels}")

    inconsistent_types = (
        (df[TARGET_COLUMN].eq(0) != df[ANALYSIS_COLUMN].eq("normal")).sum()
    )
    if inconsistent_types:
        raise ValueError(
            f"{ANALYSIS_COLUMN} disagrees with {TARGET_COLUMN} "
            f"for {int(inconsistent_types)} rows"
        )

    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def preprocess() -> dict:
    df = load_data()
    feature_columns = FEATURE_COLUMNS
    if len(df) < 3:
        raise ValueError("Dataset must have at least three rows to create data splits")

    X = engineer_features(df)
    y = df[TARGET_COLUMN].astype(int)

    test_start = int(len(df) * 0.80)
    validation_start = int(test_start * 0.80)
    if validation_start == 0 or validation_start == test_start:
        raise ValueError(
            "Dataset is too small to create train, validation, and test splits"
        )

    X_train = X.iloc[:validation_start]
    X_validation = X.iloc[validation_start:test_start]
    X_test = X.iloc[test_start:]
    y_train = y.iloc[:validation_start]
    y_validation = y.iloc[validation_start:test_start]
    y_test = y.iloc[test_start:]
    if y_train.nunique() != 2:
        raise ValueError("Training split must contain normal and anomalous rows")

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_validation_scaled = scaler.transform(X_validation)
    X_test_scaled = scaler.transform(X_test)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(scaler, OUTPUT_DIR / "scaler.joblib")
    np.savez(
        OUTPUT_DIR / "processed_data.npz",
        X_train=X_train_scaled,
        X_validation=X_validation_scaled,
        X_test=X_test_scaled,
        y_train=y_train.to_numpy(),
        y_validation=y_validation.to_numpy(),
        y_test=y_test.to_numpy(),
    )
    joblib.dump(feature_columns, OUTPUT_DIR / "feature_columns.joblib")

    evaluation_metadata = df.iloc[validation_start:].loc[
        :, ["timestamp", TARGET_COLUMN, ANALYSIS_COLUMN]
    ].copy()
    evaluation_metadata.insert(
        0,
        "split",
        ["validation"] * len(y_validation) + ["test"] * len(y_test),
    )
    evaluation_metadata.to_csv(OUTPUT_DIR / "evaluation_metadata.csv", index=False)

    print("Preprocessing complete")
    print("Training rows:", len(X_train))
    print("Validation rows:", len(X_validation))
    print("Test rows:", len(X_test))
    print("Training anomalies:", int(y_train.sum()))
    print("Validation anomalies:", int(y_validation.sum()))
    print("Test anomalies:", int(y_test.sum()))
    print("Feature columns:", feature_columns)
    print("Preprocessing outputs:", OUTPUT_DIR)

    return {
        "test_count": len(X_test),
        "test_anomalies": int(y_test.sum()),
        "feature_columns": feature_columns,
    }


if __name__ == "__main__":
    preprocess()
