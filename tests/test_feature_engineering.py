import unittest

import pandas as pd

from EDA.feature_engineering import FEATURE_COLUMNS, engineer_features


class FeatureEngineeringTests(unittest.TestCase):
    def test_selects_meter_and_time_features_only(self) -> None:
        sample = pd.DataFrame(
            {
                "timestamp": ["2026-10-01 08:00:00"],
                "voltage": [230.0],
                "current": [1.2],
                "power": [250.0],
                "frequency": [50.0],
                "power_factor": [0.9],
                "active_computers": [10],
                "is_anomaly": [0],
                "anomaly_type": ["normal"],
            }
        )

        features = engineer_features(sample)

        self.assertEqual(list(features.columns), FEATURE_COLUMNS)
        self.assertNotIn("active_computers", features.columns)
        self.assertNotIn("is_anomaly", features.columns)
        self.assertNotIn("anomaly_type", features.columns)

    def test_cyclical_features_wrap_at_day_and_week_boundaries(self) -> None:
        sample = pd.DataFrame(
            {
                "timestamp": ["2026-10-04 23:55:00", "2026-10-05 00:00:00"],
                "voltage": [230.0, 230.0],
                "current": [1.2, 1.2],
                "power": [250.0, 250.0],
                "frequency": [50.0, 50.0],
                "power_factor": [0.9, 0.9],
            }
        )

        features = engineer_features(sample)

        hour_distance = (
            (features.loc[0, "hour_sin"] - features.loc[1, "hour_sin"]) ** 2
            + (features.loc[0, "hour_cos"] - features.loc[1, "hour_cos"]) ** 2
        ) ** 0.5
        week_distance = (
            (features.loc[0, "week_sin"] - features.loc[1, "week_sin"]) ** 2
            + (features.loc[0, "week_cos"] - features.loc[1, "week_cos"]) ** 2
        ) ** 0.5

        self.assertLess(hour_distance, 0.03)
        self.assertLess(week_distance, 0.01)


if __name__ == "__main__":
    unittest.main()
