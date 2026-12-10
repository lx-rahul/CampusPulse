import json
import time
from itertools import cycle
from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, Response, render_template, stream_with_context


PROJECT_ROOT = Path(__file__).resolve().parent
TEST_DATA_PATH = PROJECT_ROOT / "Dataset" / "cp_test_data.csv"
MODEL_DIR = PROJECT_ROOT / "models"

app = Flask(__name__)


def load_live_components():
    test_data = pd.read_csv(TEST_DATA_PATH)
    model = joblib.load(MODEL_DIR / "anomaly_model.joblib")
    scaler = joblib.load(MODEL_DIR / "scaler.joblib")
    feature_columns = joblib.load(MODEL_DIR / "feature_columns.joblib")
    threshold = joblib.load(MODEL_DIR / "anomaly_threshold.joblib")
    return test_data, model, scaler, feature_columns, threshold


@app.route("/")
def dashboard():
    metrics = joblib.load(MODEL_DIR / "metrics.joblib")
    test_data = pd.read_csv(TEST_DATA_PATH)
    return render_template(
        "dashboard.html",
        metrics=metrics,
        test_count=len(test_data),
        test_anomalies=int(test_data["is_anomaly"].sum()),
    )


@app.route("/api/stream")
def stream():
    test_data, model, scaler, feature_columns, threshold = load_live_components()
    rows = test_data
    rows = rows.iloc[::5].reset_index(drop=True)

    @stream_with_context
    def event_stream():
        for _, row in cycle(rows.iterrows()):
            features = row[feature_columns].to_frame().T
            features = features.astype(float)
            probability = float(
                model.predict_proba(scaler.transform(features))[0][1]
            )
            prediction = int(probability >= threshold)

            payload = {
                "timestamp": str(row["timestamp"]),
                "voltage": float(row["voltage"]),
                "current": float(row["current"]),
                "power": float(row["power"]),
                "frequency": float(row["frequency"]),
                "power_factor": float(row["power_factor"]),
                "active_computers": int(row["active_computers"]),
                "actual": int(row["is_anomaly"]),
                "actual_type": str(row["anomaly_type"]),
                "prediction": prediction,
                "probability": round(probability, 4),
            }
            yield f"data: {json.dumps(payload)}\n\n"
            time.sleep(1)

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Content-Type": "text/event-stream",
    }
    return Response(event_stream(), headers=headers)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
