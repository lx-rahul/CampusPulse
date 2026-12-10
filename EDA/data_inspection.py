from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "Dataset" / "cp_dataset.csv"
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def run_eda() -> None:
    df = pd.read_csv(DATA_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Dataset shape:", df.shape)
    print("\nData quality:")
    print("Missing values:", int(df.isna().sum().sum()))
    print("Duplicate rows:", int(df.duplicated().sum()))
    print("\nAnomaly distribution:")
    print(df["is_anomaly"].value_counts().sort_index())
    print("\nAnomaly types:")
    print(df["anomaly_type"].value_counts())

    numeric_columns = [
        "voltage", "current", "power", "energy",
        "frequency", "power_factor", "active_computers",
    ]
    print("\nNumeric summary:")
    print(df[numeric_columns].describe().round(3))

    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    for ax, column in zip(axes.flat, numeric_columns[:6]):
        for anomaly, group in df.groupby("is_anomaly"):
            ax.hist(
                group[column],
                bins=50,
                alpha=0.65,
                label="Anomaly" if anomaly == 1 else "Normal",
                density=True,
            )
        ax.set_title(column)
        ax.set_xlabel(column)
        ax.legend()
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "eda_distribution.png", dpi=150)
    plt.close(fig)

    anomaly_counts = df["anomaly_type"].value_counts()
    anomaly_counts.plot(kind="bar", figsize=(8, 4), color="#4f46e5")
    plt.title("CampusPulse Anomaly Distribution")
    plt.ylabel("Rows")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "eda_anomaly_types.png", dpi=150)
    plt.close()

    print(f"\nEDA charts saved to {OUTPUT_DIR}")


if __name__ == "__main__":
    run_eda()
