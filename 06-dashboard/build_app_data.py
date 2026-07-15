"""Build compact, deployment-safe datasets for the StreamFlow dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02-data" / "generated"
OUTPUT = Path(__file__).resolve().parent / "app_data"


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total == 0:
        return (np.nan, np.nan)
    rate = successes / total
    denominator = 1 + z**2 / total
    centre = (rate + z**2 / (2 * total)) / denominator
    margin = z * np.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2)) / denominator
    return centre - margin, centre + margin


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    users = pd.read_csv(RAW / "users.csv", parse_dates=["signup_date"])
    subscriptions = pd.read_csv(RAW / "subscriptions.csv", parse_dates=["start_date", "end_date"])
    assignments = pd.read_csv(RAW / "ab_test_assignment.csv", parse_dates=["assigned_at"])
    events = pd.read_csv(RAW / "events.csv", parse_dates=["event_timestamp"])

    experiment = assignments.query("eligible == 1").merge(users, on="user_id", validate="one_to_one")
    experiment = experiment.merge(subscriptions, on="user_id", validate="one_to_one")

    event_flags = events.assign(
        login=lambda frame: frame.event_type.eq("login").astype(int),
        watch=lambda frame: frame.event_type.eq("watch").astype(int),
        feature_click=lambda frame: frame.event_type.eq("feature_click").astype(int),
        complaint=lambda frame: frame.event_type.eq("complaint").astype(int),
    ).groupby("user_id", as_index=False).agg(
        login_events=("login", "sum"),
        watch_events=("watch", "sum"),
        feature_click_events=("feature_click", "sum"),
        complaint_events=("complaint", "sum"),
        watch_minutes=("watch_minutes", "sum"),
        last_event_at=("event_timestamp", "max"),
    )
    experiment = experiment.merge(event_flags, on="user_id", how="left")
    count_columns = ["login_events", "watch_events", "feature_click_events", "complaint_events", "watch_minutes"]
    experiment[count_columns] = experiment[count_columns].fillna(0)
    experiment["activated"] = (experiment["watch_events"] > 0).astype(int)
    experiment["engaged"] = (experiment["watch_events"] >= 3).astype(int)
    experiment["churned"] = experiment["status"].eq("churned").astype(int)
    experiment["complained"] = (experiment["complaint_events"] > 0).astype(int)
    experiment["assigned_date"] = experiment["assigned_at"].dt.date

    columns = [
        "user_id", "variant", "assigned_date", "age_band", "gender", "country",
        "acquisition_channel", "device_type", "plan_tier", "monthly_price_usd",
        "premium_adopted", "activated", "engaged", "churned", "complained",
        "login_events", "watch_events", "feature_click_events", "watch_minutes",
    ]
    experiment[columns].to_csv(OUTPUT / "experiment_users.csv", index=False)

    event_daily = events.merge(assignments[["user_id", "variant", "eligible"]], on="user_id", how="inner").query("eligible == 1")
    event_daily["date"] = event_daily["event_timestamp"].dt.date
    daily = event_daily.groupby(["date", "variant"], as_index=False).agg(
        active_users=("user_id", "nunique"),
        events=("event_id", "count"),
        watch_minutes=("watch_minutes", "sum"),
    )
    daily.to_csv(OUTPUT / "daily_activity.csv", index=False)

    retention_rows: list[dict[str, object]] = []
    event_dates = events.loc[events.event_type.isin(["login", "watch"]), ["user_id", "event_timestamp"]]
    retained = assignments.query("eligible == 1")[["user_id", "variant", "assigned_at"]].merge(event_dates, on="user_id", how="left")
    retained["day"] = (retained["event_timestamp"].dt.normalize() - retained["assigned_at"].dt.normalize()).dt.days
    for variant, group in retained.groupby("variant"):
        denominator = group["user_id"].nunique()
        for day in (1, 7, 30):
            successes = group.loc[group["day"].between(day, day + 2), "user_id"].nunique()
            low, high = wilson_interval(successes, denominator)
            retention_rows.append({"variant": variant, "day": day, "retention_rate": successes / denominator, "ci_low": low, "ci_high": high, "users": denominator})
    pd.DataFrame(retention_rows).to_csv(OUTPUT / "retention.csv", index=False)

    metrics = {}
    grouped = experiment.groupby("variant")
    for variant, group in grouped:
        metrics[variant] = {
            "users": int(len(group)),
            "arpu": round(float(group.monthly_price_usd.mean()), 4),
            "activation_rate": round(float(group.activated.mean()), 4),
            "churn_rate": round(float(group.churned.mean()), 4),
            "complaint_rate": round(float(group.complained.mean()), 4),
            "premium_adoption": round(float(group.premium_adopted.mean()), 4),
        }
    metrics["effects"] = {
        "arpu_absolute_lift": round(metrics["treatment"]["arpu"] - metrics["control"]["arpu"], 4),
        "arpu_relative_lift": round(metrics["treatment"]["arpu"] / metrics["control"]["arpu"] - 1, 4),
        "churn_delta_pp": round((metrics["treatment"]["churn_rate"] - metrics["control"]["churn_rate"]) * 100, 4),
        "complaint_delta_pp": round((metrics["treatment"]["complaint_rate"] - metrics["control"]["complaint_rate"]) * 100, 4),
    }
    (OUTPUT / "kpis.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"Built dashboard assets in {OUTPUT}")


if __name__ == "__main__":
    main()

