import numpy as np
import pandas as pd

df = pd.read_csv("../Dataset/cp_dataset.csv")

print("Dataset generated successfully!")
print("Shape:", df.shape)

print("\nAnomaly distribution:")
print(df["is_anomaly"].value_counts())

print("\nLab status:")
print(df["is_lab_open"].value_counts())

print("\nFirst five rows:")
print(df.head())
print(df["active_computers"].value_counts().head(15))

print(df.groupby("is_lab_open")["active_computers"].mean())
