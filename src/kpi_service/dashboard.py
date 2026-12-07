"""The kpi-service ROI dashboard. Start it with: uv run kpi-dashboard"""

from datetime import date

import httpx
import streamlit as st

from kpi_service.client import fetch_metrics
from kpi_service.config import Settings
from kpi_service.dashboard_data import CHANNEL_NAMES, channels_frame, headline, months_frame
from kpi_service.models import Channel, MonthSummary

FIRST_DAY = date(2025, 1, 1)
LAST_DAY = date(2026, 12, 31)
ALL_CHANNELS = "All channels"
NAME_TO_CHANNEL = {name: channel for channel, name in CHANNEL_NAMES.items()}

st.set_page_config(page_title="ROI dashboard | kpi-service", layout="wide")

settings = Settings()
api_key = settings.api_key.get_secret_value() if settings.api_key else ""
if not api_key:
    st.error("KPI_API_KEY isn't set, so the dashboard can't call the API.")
    st.stop()


@st.cache_data(ttl=300, show_spinner="Fetching the figures...")
def get_months(start: date, end: date, channel: Channel | None) -> list[MonthSummary]:
    """Ask the API for monthly figures, remembering each answer for 5 minutes."""
    # A sleeping free API takes about a minute to wake, so allow 70 seconds
    return fetch_metrics(settings.api_url, api_key, start, end, channel, timeout=70, attempts=2)


st.title("Marketing ROI dashboard")
st.caption("Made-up demo data for illustration. Built on kpi-service.")

with st.sidebar:
    st.header("Filters")
    picked = st.date_input(
        "Dates",
        value=(date(2026, 1, 1), LAST_DAY),
        min_value=FIRST_DAY,
        max_value=LAST_DAY,
        format="DD/MM/YYYY",
    )
    channel_name = st.selectbox("Channel", [ALL_CHANNELS, *CHANNEL_NAMES.values()])

# While someone is choosing a range, Streamlit briefly returns only the start date
dates = list(picked) if isinstance(picked, tuple) else []
if len(dates) != 2:
    st.info("Pick an end date to finish choosing the range.")
    st.stop()
start, end = dates
channel = NAME_TO_CHANNEL.get(channel_name or ALL_CHANNELS)  # None means all channels

try:
    months = get_months(start, end, channel)
    by_channel = {c: get_months(start, end, c) for c in Channel} if channel is None else {}
except httpx.HTTPError:
    st.error("The API didn't answer. If it's been idle it can take a minute to wake, so try again.")
    st.stop()

if not months:
    st.warning("There's no data for those dates.")
    st.stop()

totals = headline(months)
revenue_tile, spend_tile, roas_tile, cos_tile = st.columns(4)
revenue_tile.metric("Revenue", f"£{totals.revenue:,.0f}")
spend_tile.metric("Spend", f"£{totals.spend:,.0f}")
roas_tile.metric("ROAS", "n/a" if totals.roas is None else f"{totals.roas:.2f}")
cos_tile.metric(
    "Cost of sale", "n/a" if totals.cost_of_sale is None else f"{totals.cost_of_sale:.1%}"
)

table = months_frame(months)
left, right = st.columns(2)
with left:
    st.subheader("Revenue and spend by month")
    st.line_chart(table, x="Month", y=["Revenue", "Spend"])
with right:
    st.subheader("ROAS by month")
    st.bar_chart(table, x="Month", y="ROAS")

if by_channel:
    st.subheader("ROAS by channel")
    by_channel_table = channels_frame(by_channel)
    st.bar_chart(by_channel_table, x="Channel", y="ROAS", horizontal=True)
    st.dataframe(by_channel_table, hide_index=True)

with st.expander("Monthly figures"):
    st.dataframe(table, hide_index=True)
