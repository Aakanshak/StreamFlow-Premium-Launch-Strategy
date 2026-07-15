"""Generate realistic, reproducible synthetic product data for StreamFlow.

Outputs
-------
users.csv
subscriptions.csv
events.csv
ab_test_assignment.csv
generation_summary.json

The experiment signal is intentionally probabilistic. With the default seed and
sample size, treatment should generally increase ARPU by roughly 8-12% while
slightly increasing churn and complaint risk. Different seeds may move the
observed estimates, as a real experiment would.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker


@dataclass(frozen=True)
class Config:
    users: int = 25_000
    seed: int = 42
    start_date: str = "2024-01-01"
    end_date: str = "2025-11-29"
    experiment_start: str = "2025-09-01"
    experiment_days: int = 90
    basic_price: float = 8.99
    standard_price: float = 12.99
    premium_price: float = 17.99


COUNTRIES = np.array(["United States", "United Kingdom", "Canada", "India", "Germany", "Australia"])
COUNTRY_PROBS = np.array([0.36, 0.14, 0.12, 0.20, 0.10, 0.08])
CHANNELS = np.array(["organic", "paid_search", "social", "referral", "partner"])
DEVICES = np.array(["mobile", "smart_tv", "web", "tablet"])
PLAN_PRICES = {"Free": 0.0, "Basic": 8.99, "Standard": 12.99}


def sigmoid(value: np.ndarray) -> np.ndarray:
    """Numerically stable logistic transform."""
    return 1.0 / (1.0 + np.exp(-np.clip(value, -30, 30)))


def weighted_dates(rng: np.random.Generator, start: pd.Timestamp, end: pd.Timestamp, size: int) -> pd.DatetimeIndex:
    """Sample signup dates with growth, summer softness, and holiday seasonality."""
    days = pd.date_range(start, end, freq="D")
    trend = np.linspace(0.75, 1.30, len(days))
    seasonal = 1.0 + 0.18 * np.sin(2 * np.pi * (days.dayofyear.to_numpy() - 305) / 365.25)
    weekend = np.where(days.dayofweek.to_numpy() >= 5, 1.10, 1.0)
    weights = np.clip(trend * seasonal * weekend, 0.05, None)
    return pd.DatetimeIndex(rng.choice(days.to_numpy(), size=size, p=weights / weights.sum()))


def build_users(config: Config, rng: np.random.Generator, fake: Faker) -> pd.DataFrame:
    """Create user demographics and acquisition attributes."""
    signup_dates = weighted_dates(rng, pd.Timestamp(config.start_date), pd.Timestamp(config.experiment_start) - pd.Timedelta(days=1), config.users)
    ages = np.clip(np.rint(rng.normal(35, 12, config.users)), 18, 75).astype(int)
    genders = rng.choice(["woman", "man", "non_binary", "prefer_not_to_say"], config.users, p=[0.47, 0.47, 0.03, 0.03])

    # Faker supplies synthetic categorical labels while NumPy controls distributions.
    fake.seed_instance(config.seed)
    profile_labels = [fake.lexify(text="segment_????").lower() for _ in range(config.users)]

    users = pd.DataFrame(
        {
            "user_id": [f"usr_{number:07d}" for number in range(1, config.users + 1)],
            "signup_date": signup_dates,
            "birth_year": pd.Timestamp(config.end_date).year - ages,
            "age_band": pd.cut(ages, bins=[17, 24, 34, 44, 54, 64, 100], labels=["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]),
            "gender": genders,
            "country": rng.choice(COUNTRIES, config.users, p=COUNTRY_PROBS),
            "acquisition_channel": rng.choice(CHANNELS, config.users, p=[0.34, 0.22, 0.18, 0.16, 0.10]),
            "device_type": rng.choice(DEVICES, config.users, p=[0.45, 0.28, 0.20, 0.07]),
            "synthetic_profile_key": profile_labels,
        }
    )
    return users.sort_values(["signup_date", "user_id"]).reset_index(drop=True)


def create_latent_behavior(users: pd.DataFrame, config: Config, rng: np.random.Generator) -> pd.DataFrame:
    """Create correlated propensities used consistently across all tables."""
    n = len(users)
    channel_quality = users["acquisition_channel"].map({"organic": 0.35, "referral": 0.45, "paid_search": -0.10, "social": -0.25, "partner": 0.10}).to_numpy()
    device_engagement = users["device_type"].map({"smart_tv": 0.45, "tablet": 0.10, "mobile": 0.05, "web": -0.10}).to_numpy()
    engagement = rng.normal(0, 0.85, n) + channel_quality + device_engagement
    price_sensitivity = rng.normal(0, 0.80, n) + users["country"].map({"India": 0.45, "United States": -0.10, "United Kingdom": -0.05, "Canada": 0.0, "Germany": 0.0, "Australia": -0.05}).to_numpy()
    tenure_days = (pd.Timestamp(config.experiment_start) - pd.to_datetime(users["signup_date"])).dt.days.to_numpy()
    return pd.DataFrame({"user_id": users["user_id"], "engagement": engagement, "price_sensitivity": price_sensitivity, "tenure_days": tenure_days})


def assign_experiment(users: pd.DataFrame, latent: pd.DataFrame, config: Config, rng: np.random.Generator) -> pd.DataFrame:
    """Randomize eligible users 50/50, stratified approximately by baseline plan later."""
    n = len(users)
    eligible = latent["tenure_days"].to_numpy() >= 14
    variant = np.full(n, "not_eligible", dtype=object)
    randomized = rng.permutation(np.flatnonzero(eligible))
    variant[randomized[: len(randomized) // 2]] = "control"
    variant[randomized[len(randomized) // 2 :]] = "treatment"
    assigned_offsets = rng.integers(0, 7, size=n)
    assigned_at = pd.Timestamp(config.experiment_start) + pd.to_timedelta(assigned_offsets, unit="D")
    assignment = pd.DataFrame(
        {
            "assignment_id": [f"asg_{number:07d}" for number in range(1, n + 1)],
            "user_id": users["user_id"],
            "variant": variant,
            "assigned_at": assigned_at.where(eligible, pd.NaT),
            "eligible": eligible.astype(int),
            "experiment_name": "premium_tier_offer_v1",
        }
    )
    return assignment


def build_subscriptions(users: pd.DataFrame, latent: pd.DataFrame, assignment: pd.DataFrame, config: Config, rng: np.random.Generator) -> pd.DataFrame:
    """Generate plan choice, treatment uptake, billing, and churn outcomes."""
    n = len(users)
    engagement = latent["engagement"].to_numpy()
    sensitivity = latent["price_sensitivity"].to_numpy()
    initial_plan = np.empty(n, dtype=object)
    plan_draw = rng.random(n)
    standard_probability = sigmoid(-0.45 + 0.65 * engagement - 0.50 * sensitivity)
    free_probability = sigmoid(-1.65 - 0.40 * engagement + 0.55 * sensitivity)
    initial_plan[plan_draw < free_probability] = "Free"
    remaining = plan_draw >= free_probability
    initial_plan[remaining & (rng.random(n) < standard_probability)] = "Standard"
    initial_plan[initial_plan == None] = "Basic"  # noqa: E711

    treatment = assignment["variant"].eq("treatment").to_numpy()
    # Calibrated to yield roughly 11-13% treatment adoption at the default seed;
    # realized lift still varies because plan mix, billing, and randomization vary.
    uptake_logit = -2.85 + 0.70 * engagement - 0.55 * sensitivity
    uptake_logit += np.where(initial_plan == "Standard", 0.85, np.where(initial_plan == "Basic", 0.20, -0.65))
    premium_adopted = treatment & (rng.random(n) < sigmoid(uptake_logit))
    current_plan = np.where(premium_adopted, "Premium", initial_plan)
    price_lookup = {"Free": 0.0, "Basic": config.basic_price, "Standard": config.standard_price, "Premium": config.premium_price}
    monthly_price = np.array([price_lookup[plan] for plan in current_plan])

    billing_cycle = np.where((monthly_price > 0) & (rng.random(n) < 0.18 + 0.08 * (engagement > 0.8)), "annual", "monthly")
    billing_cycle = np.where(monthly_price == 0, "none", billing_cycle)
    monthly_price = np.where(billing_cycle == "annual", monthly_price * 0.90, monthly_price)

    churn_logit = -2.75 - 0.58 * engagement + 0.45 * sensitivity
    churn_logit += np.where(initial_plan == "Free", 0.28, 0.0)
    churn_logit += treatment * (0.07 + 0.13 * (sensitivity > 0.8)) + premium_adopted * 0.10
    churned = rng.random(n) < sigmoid(churn_logit)
    churn_day = rng.integers(7, config.experiment_days + 1, size=n)
    end_date = pd.Timestamp(config.experiment_start) + pd.to_timedelta(churn_day, unit="D")

    subscriptions = pd.DataFrame(
        {
            "subscription_id": [f"sub_{number:07d}" for number in range(1, n + 1)],
            "user_id": users["user_id"],
            "initial_plan_tier": initial_plan,
            "plan_tier": current_plan,
            "monthly_price_usd": np.round(monthly_price, 2),
            "billing_cycle": billing_cycle,
            "start_date": users["signup_date"],
            "premium_adopted": premium_adopted.astype(int),
            "status": np.where(churned, "churned", "active"),
            "end_date": pd.Series(end_date).where(churned, pd.NaT),
        }
    )
    return subscriptions


def build_events(users: pd.DataFrame, latent: pd.DataFrame, assignment: pd.DataFrame, subscriptions: pd.DataFrame, config: Config, rng: np.random.Generator) -> pd.DataFrame:
    """Generate event-level product behavior during the experiment window."""
    experiment_start = pd.Timestamp(config.experiment_start)
    observation_end = min(pd.Timestamp(config.end_date), experiment_start + pd.Timedelta(days=config.experiment_days - 1))
    rows: list[pd.DataFrame] = []
    event_counter = 1

    variant_by_user = assignment.set_index("user_id")["variant"]
    sub_by_user = subscriptions.set_index("user_id")
    latent_by_user = latent.set_index("user_id")

    for user_id in users["user_id"]:
        engagement = float(latent_by_user.at[user_id, "engagement"])
        variant = variant_by_user.at[user_id]
        premium = int(sub_by_user.at[user_id, "premium_adopted"])
        user_end = sub_by_user.at[user_id, "end_date"]
        active_end = observation_end if pd.isna(user_end) else min(observation_end, pd.Timestamp(user_end))
        active_days = max(1, (active_end - experiment_start).days + 1)

        login_count = int(np.clip(rng.poisson(active_days * (0.08 + 0.16 * sigmoid(np.array([engagement]))[0])), 0, 45))
        if login_count == 0:
            continue
        offsets = rng.integers(0, active_days, size=login_count)
        hours = np.clip(rng.normal(20, 4, login_count), 0, 23).astype(int)
        login_times = experiment_start + pd.to_timedelta(offsets, unit="D") + pd.to_timedelta(hours, unit="h") + pd.to_timedelta(rng.integers(0, 60, login_count), unit="m")
        sessions = [f"ses_{user_id[4:]}_{number:03d}" for number in range(1, login_count + 1)]

        user_rows: list[dict[str, object]] = []
        for timestamp, session in zip(login_times, sessions):
            user_rows.append({"event_timestamp": timestamp, "event_type": "login", "feature_name": "app_open", "watch_minutes": 0.0, "session_id": session})
            if rng.random() < 0.64 + 0.20 * sigmoid(np.array([engagement]))[0]:
                watch_minutes = float(np.clip(rng.gamma(2.2 + 0.25 * premium, 18 + 3 * premium), 2, 240))
                user_rows.append({"event_timestamp": timestamp + pd.Timedelta(minutes=int(rng.integers(1, 8))), "event_type": "watch", "feature_name": "stream_content", "watch_minutes": round(watch_minutes, 1), "session_id": session})
            if rng.random() < 0.16 + 0.09 * premium:
                feature = rng.choice(["downloads", "multi_device", "recommendations", "premium_audio"], p=[0.30, 0.20, 0.35, 0.15])
                user_rows.append({"event_timestamp": timestamp + pd.Timedelta(minutes=int(rng.integers(1, 15))), "event_type": "feature_click", "feature_name": feature, "watch_minutes": 0.0, "session_id": session})

        if sub_by_user.at[user_id, "status"] == "churned":
            user_rows.append({"event_timestamp": pd.Timestamp(user_end), "event_type": "churn", "feature_name": "subscription_cancel", "watch_minutes": 0.0, "session_id": None})

        complaint_probability = 0.010 + (0.006 if variant == "treatment" else 0.0) + 0.006 * premium
        if rng.random() < complaint_probability:
            user_rows.append({"event_timestamp": experiment_start + pd.Timedelta(days=int(rng.integers(1, active_days))), "event_type": "complaint", "feature_name": rng.choice(["pricing", "billing", "content", "technical"]), "watch_minutes": 0.0, "session_id": None})

        frame = pd.DataFrame(user_rows)
        frame.insert(0, "event_id", [f"evt_{number:010d}" for number in range(event_counter, event_counter + len(frame))])
        frame.insert(1, "user_id", user_id)
        event_counter += len(frame)
        rows.append(frame)

    if not rows:
        return pd.DataFrame(columns=["event_id", "user_id", "event_timestamp", "event_type", "feature_name", "watch_minutes", "session_id"])
    return pd.concat(rows, ignore_index=True).sort_values(["event_timestamp", "event_id"]).reset_index(drop=True)


def summarize(users: pd.DataFrame, subscriptions: pd.DataFrame, events: pd.DataFrame, assignment: pd.DataFrame, config: Config) -> dict[str, object]:
    """Return QA metrics that make the embedded experiment signal inspectable."""
    experiment = assignment.loc[assignment["eligible"].eq(1), ["user_id", "variant"]].merge(
        subscriptions[["user_id", "monthly_price_usd", "premium_adopted", "status"]], on="user_id", validate="one_to_one"
    )
    metrics = experiment.groupby("variant").agg(
        users=("user_id", "nunique"),
        arpu=("monthly_price_usd", "mean"),
        premium_adoption=("premium_adopted", "mean"),
        churn_rate=("status", lambda values: values.eq("churned").mean()),
    )
    complaint_users = events.loc[events["event_type"].eq("complaint"), "user_id"].drop_duplicates()
    experiment["complained"] = experiment["user_id"].isin(complaint_users)
    complaint_rates = experiment.groupby("variant")["complained"].mean()
    control_arpu = float(metrics.loc["control", "arpu"])
    treatment_arpu = float(metrics.loc["treatment", "arpu"])
    return {
        "config": asdict(config),
        "row_counts": {"users": len(users), "subscriptions": len(subscriptions), "events": len(events), "ab_test_assignment": len(assignment)},
        "experiment_observed": {
            "control_arpu_usd": round(control_arpu, 4),
            "treatment_arpu_usd": round(treatment_arpu, 4),
            "arpu_relative_lift": round(treatment_arpu / control_arpu - 1, 4),
            "control_churn_rate": round(float(metrics.loc["control", "churn_rate"]), 4),
            "treatment_churn_rate": round(float(metrics.loc["treatment", "churn_rate"]), 4),
            "control_complaint_rate": round(float(complaint_rates.loc["control"]), 4),
            "treatment_complaint_rate": round(float(complaint_rates.loc["treatment"]), 4),
            "treatment_premium_adoption": round(float(metrics.loc["treatment", "premium_adoption"]), 4),
        },
        "notes": [
            "Observed values are synthetic realized outcomes, not guaranteed targets.",
            "Formal hypothesis tests and confidence intervals belong in phase 3.",
        ],
    }


def write_outputs(output_dir: Path, tables: dict[str, pd.DataFrame], summary: dict[str, object]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, table in tables.items():
        table.to_csv(output_dir / filename, index=False, date_format="%Y-%m-%d %H:%M:%S")
    (output_dir / "generation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate synthetic StreamFlow product and experiment data.")
    parser.add_argument("--users", type=int, default=25_000, help="Number of users (default: 25000).")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42).")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "generated")
    parser.add_argument("--basic-price", type=float, default=8.99)
    parser.add_argument("--standard-price", type=float, default=12.99)
    parser.add_argument("--premium-price", type=float, default=17.99)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.users < 100:
        raise ValueError("--users must be at least 100 for a meaningful synthetic sample.")
    if not 0 <= args.basic_price < args.standard_price < args.premium_price:
        raise ValueError("Prices must satisfy 0 <= Basic < Standard < Premium.")

    config = Config(users=args.users, seed=args.seed, basic_price=args.basic_price, standard_price=args.standard_price, premium_price=args.premium_price)
    rng = np.random.default_rng(config.seed)
    fake = Faker()

    users = build_users(config, rng, fake)
    latent = create_latent_behavior(users, config, rng)
    assignment = assign_experiment(users, latent, config, rng)
    subscriptions = build_subscriptions(users, latent, assignment, config, rng)
    events = build_events(users, latent, assignment, subscriptions, config, rng)
    summary = summarize(users, subscriptions, events, assignment, config)

    write_outputs(
        args.output_dir,
        {
            "users.csv": users,
            "subscriptions.csv": subscriptions,
            "events.csv": events,
            "ab_test_assignment.csv": assignment,
        },
        summary,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
