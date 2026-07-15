"""StreamFlow Premium Launch Strategy decision dashboard."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from scipy import stats


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "app_data"
COLORS = {"control": "#64748B", "treatment": "#7C3AED"}

st.set_page_config(page_title="StreamFlow Premium Strategy", page_icon="▶", layout="wide")

st.markdown(
    """
    <style>
    .stApp {background: #F7F8FC; color: #111827;}
    [data-testid="stSidebar"] {background: #111827;}
    [data-testid="stSidebar"] * {color: #F8FAFC;}
    .hero {padding: 1.5rem 1.7rem; border-radius: 18px; color: white;
           background: linear-gradient(120deg,#111827 0%,#312E81 55%,#7C3AED 100%);
           box-shadow: 0 12px 30px rgba(49,46,129,.20); margin-bottom: 1.2rem;}
    .eyebrow {font-size:.76rem; letter-spacing:.14em; text-transform:uppercase; opacity:.75;}
    .hero h1 {margin:.25rem 0 .4rem; font-size:2.25rem;}
    .hero p {margin:0; max-width:850px; color:#E0E7FF;}
    .decision {background:#ECFDF5; border:1px solid #A7F3D0; border-left:5px solid #10B981;
               padding:1rem 1.2rem; border-radius:12px; margin:.4rem 0 1.2rem;}
    div[data-testid="stMetric"] {background:white; border:1px solid #E5E7EB; padding:1rem;
                                border-radius:14px; box-shadow:0 4px 12px rgba(15,23,42,.05);}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    users = pd.read_csv(DATA_DIR / "experiment_users.csv", parse_dates=["assigned_date"])
    daily = pd.read_csv(DATA_DIR / "daily_activity.csv", parse_dates=["date"])
    retention = pd.read_csv(DATA_DIR / "retention.csv")
    return users, daily, retention


def mean_difference_ci(control: pd.Series, treatment: pd.Series) -> tuple[float, float, float, float]:
    difference = treatment.mean() - control.mean()
    se = np.sqrt(control.var(ddof=1) / len(control) + treatment.var(ddof=1) / len(treatment))
    low, high = difference - 1.96 * se, difference + 1.96 * se
    _, p_value = stats.ttest_ind(treatment, control, equal_var=False)
    return float(difference), float(low), float(high), float(p_value)


users, daily, retention = load_data()

with st.sidebar:
    st.markdown("## StreamFlow")
    st.caption("PREMIUM LAUNCH CONTROL ROOM")
    selected_countries = st.multiselect("Country", sorted(users.country.unique()), default=[])
    selected_devices = st.multiselect("Device", sorted(users.device_type.unique()), default=[])
    selected_channels = st.multiselect("Acquisition channel", sorted(users.acquisition_channel.unique()), default=[])
    selected_plans = st.multiselect("Current plan", sorted(users.plan_tier.unique()), default=[])
    min_date, max_date = users.assigned_date.min().date(), users.assigned_date.max().date()
    date_range = st.date_input("Assignment date", value=(min_date, max_date), min_value=min_date, max_value=max_date)
    st.divider()
    st.caption("Synthetic portfolio data · Seed 42 · 90-day experiment")

filtered = users.copy()
for column, selection in (("country", selected_countries), ("device_type", selected_devices), ("acquisition_channel", selected_channels), ("plan_tier", selected_plans)):
    if selection:
        filtered = filtered[filtered[column].isin(selection)]
if isinstance(date_range, tuple) and len(date_range) == 2:
    filtered = filtered[filtered.assigned_date.dt.date.between(date_range[0], date_range[1])]

st.markdown(
    """<div class="hero"><div class="eyebrow">Executive experiment readout</div>
    <h1>Should StreamFlow launch Premium?</h1>
    <p>Revenue upside, customer guardrails, retention, and funnel performance in one decision surface.</p></div>""",
    unsafe_allow_html=True,
)

if filtered.empty or filtered.variant.nunique() < 2:
    st.warning("The selected filters do not contain both experiment variants. Broaden the filters to compare treatment and control.")
    st.stop()

control = filtered.query("variant == 'control'")
treatment = filtered.query("variant == 'treatment'")
arpu_diff, ci_low, ci_high, p_value = mean_difference_ci(control.monthly_price_usd, treatment.monthly_price_usd)
relative_lift = arpu_diff / control.monthly_price_usd.mean()
churn_delta = treatment.churned.mean() - control.churned.mean()

decision = "Proceed with a targeted phased launch" if ci_low > 0 and churn_delta < 0.01 else "Iterate and retest before broad launch"
st.markdown(f'<div class="decision"><strong>Recommendation:</strong> {decision}. Treatment ARPU is {relative_lift:.1%} higher; the 95% CI for absolute monthly lift is ${ci_low:.2f} to ${ci_high:.2f}.</div>', unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Treatment ARPU", f"${treatment.monthly_price_usd.mean():.2f}", f"{relative_lift:.1%} vs control")
c2.metric("Treatment churn", f"{treatment.churned.mean():.2%}", f"{churn_delta*100:+.2f} pp")
c3.metric("Activation", f"{treatment.activated.mean():.1%}", f"{(treatment.activated.mean()-control.activated.mean())*100:+.2f} pp")
c4.metric("Premium adoption", f"{treatment.premium_adopted.mean():.1%}", "Treatment group")

tab1, tab2, tab3 = st.tabs(["Experiment", "Retention & funnel", "Segments"])

with tab1:
    left, right = st.columns([1.05, 1])
    with left:
        st.subheader("ARPU by experiment variant")
        means = filtered.groupby("variant").monthly_price_usd.agg(["mean", "std", "count"]).reset_index()
        means["margin"] = 1.96 * means["std"] / np.sqrt(means["count"])
        fig = go.Figure(go.Bar(x=means.variant, y=means["mean"], error_y=dict(type="data", array=means.margin), marker_color=[COLORS[v] for v in means.variant], text=means["mean"].map(lambda x: f"${x:.2f}"), textposition="outside"))
        fig.update_layout(yaxis_title="Monthly ARPU (USD)", xaxis_title=None, showlegend=False, margin=dict(t=20), height=380)
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Causal effect and guardrails")
        effect = pd.DataFrame({
            "Metric": ["ARPU lift ($)", "Churn delta (pp)", "Complaint delta (pp)", "Activation delta (pp)"],
            "Treatment effect": [arpu_diff, churn_delta * 100, (treatment.complained.mean()-control.complained.mean())*100, (treatment.activated.mean()-control.activated.mean())*100],
        })
        fig = px.bar(effect, x="Treatment effect", y="Metric", orientation="h", color="Treatment effect", color_continuous_scale=["#EF4444", "#E5E7EB", "#10B981"], color_continuous_midpoint=0, text_auto=".2f")
        fig.update_layout(coloraxis_showscale=False, margin=dict(t=20), height=380)
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Welch t-test for ARPU: p = {p_value:.4g}. Effect size and confidence interval remain the primary decision evidence.")

with tab2:
    left, right = st.columns(2)
    with left:
        st.subheader("D1 / D7 / D30 retention")
        fig = px.line(retention, x="day", y="retention_rate", color="variant", markers=True, color_discrete_map=COLORS)
        for variant in retention.variant.unique():
            part = retention[retention.variant == variant]
            fig.add_trace(go.Scatter(x=part.day, y=part.ci_high, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=part.day, y=part.ci_low, mode="lines", line=dict(width=0), fill="tonexty", opacity=.12, showlegend=False, hoverinfo="skip"))
        fig.update_layout(yaxis_tickformat=".0%", yaxis_title="Retained users", xaxis_title="Day after assignment", height=390, margin=dict(t=20))
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Experiment funnel")
        funnel = pd.DataFrame({
            "Stage": ["Assigned", "Activated", "Engaged 3+ times", "Premium adopted"],
            "Users": [len(treatment), treatment.activated.sum(), treatment.engaged.sum(), treatment.premium_adopted.sum()],
        })
        fig = go.Figure(go.Funnel(y=funnel.Stage, x=funnel.Users, textinfo="value+percent initial", marker_color="#7C3AED"))
        fig.update_layout(height=390, margin=dict(t=20))
        st.plotly_chart(fig, width="stretch")

with tab3:
    st.subheader("Where does Premium create the most value?")
    dimension = st.selectbox("Segment view", ["country", "device_type", "acquisition_channel", "age_band"], format_func=lambda value: value.replace("_", " ").title())
    segment = filtered.groupby([dimension, "variant"], observed=True).agg(arpu=("monthly_price_usd", "mean"), users=("user_id", "count"), churn=("churned", "mean")).reset_index()
    pivot = segment.pivot(index=dimension, columns="variant", values="arpu").dropna()
    pivot["relative_lift"] = pivot.treatment / pivot.control - 1
    pivot = pivot.reset_index().sort_values("relative_lift", ascending=True)
    fig = px.bar(pivot, x="relative_lift", y=dimension, orientation="h", text_auto=".1%", color="relative_lift", color_continuous_scale="Purples")
    fig.update_layout(xaxis_tickformat=".0%", xaxis_title="Treatment ARPU lift", coloraxis_showscale=False, height=420, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")

st.divider()
st.caption("So what? Premium clears the revenue threshold in this synthetic experiment, but the small churn and complaint increases support a targeted rollout with explicit guardrail monitoring—not an uncontrolled global launch.")
