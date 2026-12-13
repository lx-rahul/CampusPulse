from pathlib import Path
import joblib
import pandas as pd

# 1. Load trained model + feature column list
BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "campuspulse_rf_model.joblib"

artifact = joblib.load(MODEL_PATH)
model = artifact["model"]
feature_columns = artifact["feature_columns"]


def predict_reading(
    timestamp_str: str,
    voltage: float,
    current: float,
    power: float,
    energy_diff: float,
    frequency: float,
    power_factor: float,
    is_lab_open: int,
    is_holiday: int,
    is_exam_day: int,
    active_pcs: int,
    recent_powers: list[float],
) -> dict:
    """Predict whether a single 5-minute reading is Normal (0) or Anomaly (1)."""
    ts = pd.to_datetime(timestamp_str)
    hour = ts.hour
    day_of_week = ts.day_of_week
    is_weekend = int(day_of_week >= 5)

    # 15-minute rolling mean (last 3 readings including current)
    window = (recent_powers[-2:] + [power]) if recent_powers else [power]
    power_rolling_mean_15m = sum(window) / len(window)

    row = pd.DataFrame([{
        "voltage": voltage,
        "current": current,
        "power": power,
        "frequency": frequency,
        "power_factor": power_factor,
        "is_lab_open": is_lab_open,
        "is_holiday": is_holiday,
        "is_exam_day": is_exam_day,
        "active_pcs": active_pcs,
        "hour": hour,
        "day_of_week": day_of_week,
        "is_weekend": is_weekend,
        "energy_diff": energy_diff,
        "power_rolling_mean_15m": power_rolling_mean_15m,
    }])[feature_columns]

    # 1. Deterministic hardware / grid safety guard (100% reliable)
    if voltage < 190.0 or voltage > 250.0:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"Grid Voltage Fault ({voltage} V — outside 190–250 V safe band)",
        }

    if power > 500.0 and power_factor < 0.70:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"SMPS / Power Factor Fault (PF = {power_factor})",
        }

    # 2. Schedule / policy guard: PCs running when lab is marked Closed -> triggers Admin confirmation
    if is_lab_open == 0 and active_pcs > 0:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"After-Hours / Closed-Schedule Usage ({active_pcs} PCs ON while Lab Closed)",
        }
    
    # 1. Deterministic hardware / grid safety guard (100% reliable)
    if voltage < 190.0 or voltage > 250.0:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"Grid Voltage Fault ({voltage} V — outside 190–250 V safe band)",
        }

    # Lab max capacity guard (90 PCs * ~85W + base load ≈ 8,500W max)
    expected_max_power = 600.0 + (active_pcs * 115.0)
    if power > 8500.0 or power > expected_max_power:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"Abnormal Power Surge / Overload ({power} W for {active_pcs} active PCs)",
        }

    if power > 500.0 and power_factor < 0.70:
        return {
            "timestamp": timestamp_str,
            "is_anomaly": 1,
            "confidence": 100.0,
            "status": "ANOMALY",
            "reason": f"SMPS / Power Factor Fault (PF = {power_factor})",
        }

    # 3. ML behavioral prediction (wastage, leakage, schedule mismatch)
    prediction = int(model.predict(row)[0])
    anomaly_prob = float(model.predict_proba(row)[0][1])

    prediction = int(model.predict(row)[0])
    anomaly_prob = float(model.predict_proba(row)[0][1])

    # Identify human-readable reason if anomaly is detected
    reason = "Normal lab operation"
    if prediction == 1:
        if voltage < 190.0 or voltage > 250.0:
            reason = f"Grid Voltage Fault ({voltage} V)"
        elif power > 500.0 and power_factor < 0.70:
            reason = f"SMPS / Power Factor Fault (PF = {power_factor})"
        elif is_lab_open == 0 and active_pcs > 0:
            reason = f"After-Hours Wastage ({active_pcs} PCs left ON)"
        else:
            reason = f"Unexplained Power Spike / Possible Leakage ({power} W with {active_pcs} PCs)"

    return {
        "timestamp": timestamp_str,
        "is_anomaly": prediction,
        "confidence": round(anomaly_prob * 100, 1),
        "status": "ANOMALY" if prediction == 1 else "NORMAL",
        "reason": reason,
    }


if __name__ == "__main__":
    # Test 4 realistic scenarios
    scenarios = [
        # 1. Normal afternoon lab (60 PCs running)
        dict(
            timestamp_str="2026-04-02 14:30:00",
            voltage=229.0, current=25.5, power=5350.0, energy_diff=0.445,
            frequency=50.0, power_factor=0.92,
            is_lab_open=1, is_holiday=0, is_exam_day=0, active_pcs=60,
            recent_powers=[5280.0, 5310.0],
        ),
        # 2. Rare Sunday Lab Exam (authorized by admin -> Normal)
        dict(
            timestamp_str="2026-04-05 11:00:00",
            voltage=230.2, current=31.0, power=6520.0, energy_diff=0.543,
            frequency=50.0, power_factor=0.92,
            is_lab_open=1, is_holiday=0, is_exam_day=1, active_pcs=75,
            recent_powers=[6490.0, 6505.0],
        ),
        # 3. Nighttime wastage (18 PCs left ON at 10:30 PM)
        dict(
            timestamp_str="2026-04-02 22:30:00",
            voltage=233.0, current=8.6, power=1810.0, energy_diff=0.151,
            frequency=50.0, power_factor=0.91,
            is_lab_open=0, is_holiday=0, is_exam_day=0, active_pcs=18,
            recent_powers=[1800.0, 1805.0],
        ),
        # 4. Midnight leakage / unaccounted load (0 PCs ON, yet 890W power draw)
        dict(
            timestamp_str="2026-04-03 03:00:00",
            voltage=234.5, current=4.3, power=890.0, energy_diff=0.074,
            frequency=50.1, power_factor=0.89,
            is_lab_open=0, is_holiday=0, is_exam_day=0, active_pcs=0,
            recent_powers=[875.0, 885.0],
        ),
    ]

    print("=== LIVE PREDICTION TEST ===")
    for s in scenarios:
        res = predict_reading(**s)
        print(f"[{res['timestamp']}] {res['status']} ({res['confidence']}%) -> {res['reason']}")