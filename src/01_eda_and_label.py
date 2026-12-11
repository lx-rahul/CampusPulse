from pathlib import Path
import numpy as np
import pandas as pd

# 1. Paths (works safely regardless of where you run the terminal from)
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_PATH = BASE_DIR / "dataset" / "campuspulse_raw_jan_mar_2026.csv"
CLEAN_PATH = BASE_DIR / "dataset" / "campuspulse_cleaned.csv"

# 2. Load & basic EDA check
df = pd.read_csv(RAW_PATH)
print("=== RAW DATASET INFO ===")
print(f"Rows: {df.shape[0]}, Columns: {df.shape[1]}")
print("Missing values:\n", df.isnull().sum()[df.isnull().sum() > 0])

df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values("timestamp").reset_index(drop=True)

# 3. Feature engineering
df["hour"] = df["timestamp"].dt.hour
df["day_of_week"] = df["timestamp"].dt.day_of_week
df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
df["energy_diff"] = df["energy"].diff().fillna(0).clip(lower=0)
df["power_rolling_mean_15m"] = df["power"].rolling(window=3, min_periods=1).mean()

# 4. Dynamic baseline & 4 anomaly rules
expected_power = (
    350.0
    + (df["active_pcs"] * 80.0)
    + np.where(df["is_lab_open"] == 1, 200.0, 0.0)
)
tolerance = np.maximum(200.0, 0.15 * expected_power)

cond_wastage = (df["is_lab_open"] == 0) & (df["active_pcs"] > 0)
cond_leakage = (df["power"] - expected_power) > tolerance
cond_voltage = (df["voltage"] < 190.0) | (df["voltage"] > 250.0)
cond_smps = (df["power"] > 500.0) & (df["power_factor"] < 0.70)

df["is_anomaly"] = (cond_wastage | cond_leakage | cond_voltage | cond_smps).astype(int)

# 5. Breakdown of anomalies found
print("\n=== ANOMALY BREAKDOWN ===")
print(f"After-hours wastage rows : {cond_wastage.sum()}")
print(f"Leakage / spike rows     : {cond_leakage.sum()}")
print(f"Voltage fault rows       : {cond_voltage.sum()}")
print(f"SMPS / PF fault rows     : {cond_smps.sum()}")
print("\nFinal Target Balance (0 = Normal, 1 = Anomaly):")
print(df["is_anomaly"].value_counts())

# 6. Save cleaned dataset (drop raw timestamp & cumulative energy)
df_cleaned = df.drop(columns=["timestamp", "energy"])
df_cleaned.to_csv(CLEAN_PATH, index=False)
print(f"\nSaved cleaned dataset to: {CLEAN_PATH}")