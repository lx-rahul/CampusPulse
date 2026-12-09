
import numpy as np
import pandas as pd

# ==================================================
# CAMPUSPULSE DATASET GENERATOR
# Computer lab only: maximum 70 computers
# 90 days, readings every 5 minutes
# ==================================================

# ---------------- SETTINGS ----------------

START_DATE = "2026-10-01"
DAYS = 90
INTERVAL = "5min"

MAX_COMPUTERS = 70

# Edit these dates according to the college calendar
HOLIDAYS = {
    "2026-10-02",
    "2026-12-25",
}

EXAM_DATES = set()

EVENT_DATES = set()

# Admin-approved openings outside the normal schedule
SPECIAL_OPEN_DATES = set()

# Extended college days (until 5 PM)
EXTENDED_DATES = set()

# ---------------- RANDOM GENERATOR ----------------

rng = np.random.default_rng(42)

timestamps = pd.date_range(
    start=START_DATE,
    periods=DAYS * 24 * 12,
    freq=INTERVAL
)

rows = []

# ==================================================
# 1. SIMULATE LAB SCHEDULE AND COMPUTER USAGE
# ==================================================

for ts in timestamps:

    date = ts.strftime("%Y-%m-%d")
    weekday = ts.weekday()
    hour = ts.hour + ts.minute / 60

    is_holiday = int(date in HOLIDAYS)
    is_exam_day = int(date in EXAM_DATES)
    is_event_day = int(date in EVENT_DATES)

    # Normal opening hours
    if weekday < 5:
        closing_time = 17 if date in EXTENDED_DATES else 16
        scheduled_open = 8 <= hour < closing_time

    elif weekday == 5:
        scheduled_open = 8 <= hour < 13

    else:
        scheduled_open = False

    # Approved Sunday/holiday openings
    if date in SPECIAL_OPEN_DATES:
        scheduled_open = 8 <= hour < 17

    # Exams and events may require the lab to open
    if is_exam_day or is_event_day:
        if weekday == 6 or is_holiday:
            scheduled_open = date in SPECIAL_OPEN_DATES
        else:
            scheduled_open = 8 <= hour < 17

    is_lab_open = int(
        scheduled_open and
        (not is_holiday or date in SPECIAL_OPEN_DATES)
    )

    # -------------------------------
    # Active computer count
    # -------------------------------

    if is_lab_open:

        if is_exam_day:
            active = rng.integers(40, 71)

        elif is_event_day:
            active = rng.integers(5, 51)

        elif weekday == 5:
            active = rng.integers(10, 36)

        elif 12.5 <= hour < 14:
            active = rng.integers(0, 6)

        elif 8 <= hour < 10:
            active = rng.integers(10, 61)

        elif 10 <= hour < 12.5:
            active = rng.integers(20, 66)

        elif 14 <= hour < 16:
            active = rng.integers(15, 66)

        elif 16 <= hour < 17:
            active = rng.integers(0, 26)

        else:
            active = rng.integers(0, 21)

    else:
        # Occasionally 1-2 computers may be used
        # outside official lab hours.
        if rng.random() < 0.015:
            active = rng.integers(1, 3)
        else:
            active = 0

    # No computer activity on holidays or
    # unapproved Sundays.
    if is_holiday and date not in SPECIAL_OPEN_DATES:
        active = 0

    if weekday == 6 and date not in SPECIAL_OPEN_DATES:
        active = 0

    rows.append([
        ts,
        is_lab_open,
        is_holiday,
        is_exam_day,
        is_event_day,
        active
    ])

df = pd.DataFrame(
    rows,
    columns=[
        "timestamp",
        "is_lab_open",
        "is_holiday",
        "is_exam_day",
        "is_event_day",
        "active_computers"
    ]
)

# ==================================================
# 2. SIMULATE COMPUTER ELECTRICAL CONSUMPTION
# ==================================================

# Different computers consume different amounts.
# Average active computer consumption is roughly
# 50-100 W in this simulation.

computer_watts = rng.uniform(
    50, 100, len(df)
)

power = (
    df["active_computers"].to_numpy() *
    computer_watts
)

# Small standby consumption when computers are off
standby = rng.uniform(0, 5, len(df))

power = np.where(
    df["active_computers"].to_numpy() == 0,
    standby,
    power
)

# Small measurement variation
power *= rng.normal(1.0, 0.02, len(df))

# ==================================================
# 3. GENERATE ELECTRICAL READINGS
# ==================================================

n = len(df)

voltage = rng.normal(230, 2.5, n)
frequency = rng.normal(50, 0.04, n)

# Power factor for active computer load
power_factor = rng.uniform(0.85, 0.98, n)

# Near-zero load: power factor is unreliable
off_mask = df["active_computers"].to_numpy() == 0
power_factor[off_mask] = rng.uniform(0.0, 0.5, off_mask.sum())

# Current calculation for single-phase supply
current = np.zeros(n)

on_mask = ~off_mask

current[on_mask] = (
    power[on_mask] /
    (voltage[on_mask] * power_factor[on_mask])
)

# Near-zero standby current
current[off_mask] = (
    power[off_mask] /
    (voltage[off_mask] * 0.90)
)

# ==================================================
# 4. CUMULATIVE ENERGY
# ==================================================

# Each reading represents 5 minutes.
# Energy is cumulative kWh, not interval energy.

interval_energy = (
    power * 5 / 60 / 1000
)

energy = np.cumsum(interval_energy)

# ==================================================
# 5. ANOMALY INJECTION
# ==================================================

df["is_anomaly"] = 0
df["anomaly_type"] = "normal"

# Inject separate anomaly events
# These are simulated test cases.

anomaly_types = [
    "power_spike",
    "high_voltage",
    "low_voltage",
    "frequency_abnormal"
]

for _ in range(35):

    start = rng.integers(0, n - 6)
    duration = rng.integers(1, 7)
    end = min(start + duration, n)

    anomaly_type = rng.choice(anomaly_types)

    df.loc[start:end - 1, "is_anomaly"] = 1
    df.loc[start:end - 1, "anomaly_type"] = anomaly_type

    if anomaly_type == "power_spike":
        power[start:end] *= rng.uniform(1.5, 2.0)

    elif anomaly_type == "high_voltage":
        voltage[start:end] += rng.uniform(15, 25)

    elif anomaly_type == "low_voltage":
        voltage[start:end] -= rng.uniform(20, 30)

    elif anomaly_type == "frequency_abnormal":
        frequency[start:end] += rng.choice([-1, 1]) * rng.uniform(0.7, 1.2)

# Recalculate current after anomalies
current = power / np.maximum(voltage * power_factor, 1)

# Update cumulative energy after power anomalies
energy = np.cumsum(power * 5 / 60 / 1000)

# ==================================================
# 6. FINAL DATASET
# ==================================================

final_df = pd.DataFrame({
    "timestamp": df["timestamp"],
    "voltage": np.round(voltage, 2),
    "current": np.round(current, 3),
    "power": np.round(power, 2),
    "energy": np.round(energy, 5),
    "frequency": np.round(frequency, 2),
    "power_factor": np.round(power_factor, 2),
    "is_lab_open": df["is_lab_open"],
    "is_holiday": df["is_holiday"],
    "is_exam_day": df["is_exam_day"],
    "is_event_day": df["is_event_day"],
    "active_computers": df["active_computers"],
    "is_anomaly": df["is_anomaly"],
    "anomaly_type": df["anomaly_type"]
})

# ==================================================
# 7. SAVE AND VALIDATE
# ==================================================

final_df.to_csv(
    "cp_dataset.csv",
    index=False
)


print("\nSaved to dataset/campuspulse_dataset.csv")
