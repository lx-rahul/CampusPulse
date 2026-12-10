import numpy as np
import pandas as pd


METER_FEATURES = [
    "voltage",
    "current",
    "power",
    "frequency",
    "power_factor",
]

TIME_FEATURES = [
    "hour_sin",
    "hour_cos",
    "week_sin",
    "week_cos",
]

FEATURE_COLUMNS = METER_FEATURES + TIME_FEATURES


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    required_columns = {"timestamp", *METER_FEATURES}
    missing_columns = sorted(required_columns - set(df.columns))
    if missing_columns:
        raise ValueError(f"Missing feature source columns: {missing_columns}")

    timestamps = pd.to_datetime(df["timestamp"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("Timestamps contain invalid values")

    non_numeric_columns = [
        column
        for column in METER_FEATURES
        if not pd.api.types.is_numeric_dtype(df[column])
    ]
    if non_numeric_columns:
        raise ValueError(f"Expected numeric meter readings: {non_numeric_columns}")

    features = df.loc[:, METER_FEATURES].copy()
    minute_of_day = (
        timestamps.dt.hour * 60
        + timestamps.dt.minute
        + timestamps.dt.second / 60
    )
    minute_of_week = timestamps.dt.day_of_week * 1440 + minute_of_day

    features["hour_sin"] = np.sin(2 * np.pi * minute_of_day / 1440)
    features["hour_cos"] = np.cos(2 * np.pi * minute_of_day / 1440)
    features["week_sin"] = np.sin(2 * np.pi * minute_of_week / 10080)
    features["week_cos"] = np.cos(2 * np.pi * minute_of_week / 10080)

    features = features.loc[:, FEATURE_COLUMNS]
    if not np.isfinite(features.to_numpy(dtype=float)).all():
        raise ValueError("Engineered features contain non-finite values")

    return features
