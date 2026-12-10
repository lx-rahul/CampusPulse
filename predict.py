import argparse
from pathlib import Path

import pandas as pd

from campuspulse_predictor import CampusPulsePredictor


PROJECT_ROOT = Path(__file__).resolve().parent
TEST_DATA_PATH = PROJECT_ROOT / "Dataset" / "cp_test_data.csv"
OUTPUT_PATH = PROJECT_ROOT / "models" / "prediction" / "test_predictions.csv"


def predict_readings(
    readings: pd.DataFrame,
    allow_experimental: bool = False,
) -> pd.DataFrame:
    predictor = CampusPulsePredictor(allow_experimental=allow_experimental)
    return predictor.predict_batch(readings)


def predict_test_file(
    input_path: Path = TEST_DATA_PATH,
    output_path: Path = OUTPUT_PATH,
    allow_experimental: bool = False,
) -> Path:
    predictor = CampusPulsePredictor(allow_experimental=allow_experimental)
    readings = pd.read_csv(input_path)
    predictions = predictor.predict_batch(readings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(output_path, index=False)
    print(f"Predicted {len(predictions)} rows to {output_path}")
    print(f"Predicted anomalies: {int(predictions['predicted_is_anomaly'].sum())}")
    print(f"Model status: {predictor.status}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Predict electrical anomalies.")
    parser.add_argument("--input", type=Path, default=TEST_DATA_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument(
        "--allow-experimental",
        action="store_true",
        help="Permit offline predictions with the evaluation-only model bundle.",
    )
    arguments = parser.parse_args()
    predict_test_file(
        input_path=arguments.input,
        output_path=arguments.output,
        allow_experimental=arguments.allow_experimental,
    )
