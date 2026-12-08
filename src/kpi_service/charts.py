"""ECharts chart definitions, built in Python.

Each function returns a plain dict that the page hands to ECharts unchanged.
Python decides what every chart shows; the browser only draws it.
"""

from typing import Any

from kpi_service.dashboard_data import ChannelTotal
from kpi_service.models import MonthSummary

# Kanso Insights colours
NAVY = "#132f4f"
RED = "#C8321F"
MUTED = "#5a6b80"
RULE = "#e3d8c4"
FONT = "Inter, system-ui, sans-serif"

Chart = dict[str, Any]


def _month_labels(months: list[MonthSummary]) -> list[str]:
    return [m.month.strftime("%b %Y") for m in months]


def _base(value_format: str) -> Chart:
    """Settings every chart shares: font, grid, tooltip, and how values are written."""
    return {
        "format": value_format,  # read by the page's script: "money" or "percent"
        "textStyle": {"fontFamily": FONT, "color": NAVY},
        "grid": {"left": 8, "right": 16, "top": 40, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis", "backgroundColor": "#ffffff", "borderColor": RULE},
        "animationDuration": 600,
    }


def _value_axis() -> Chart:
    return {
        "type": "value",
        "splitLine": {"lineStyle": {"color": RULE, "type": "dashed"}},
        "axisLabel": {"color": MUTED},
    }


def _category_axis(labels: list[str]) -> Chart:
    return {
        "type": "category",
        "data": labels,
        "axisTick": {"show": False},
        "axisLine": {"lineStyle": {"color": RULE}},
        "axisLabel": {"color": MUTED},
    }


def _signed_bar(value: float | None, radius: list[int]) -> Chart | None:
    """One bar: navy above zero, red below, so a loss stands out. None leaves a gap."""
    if value is None:
        return None
    return {
        "value": round(value, 4),
        "itemStyle": {"color": NAVY if value >= 0 else RED, "borderRadius": radius},
    }


def trend_chart(months: list[MonthSummary]) -> Chart:
    """Revenue (ex VAT), invoice margin, and spend by month."""
    chart = _base("money")
    chart.update(
        {
            "legend": {"top": 0, "left": 0, "icon": "roundRect", "textStyle": {"color": MUTED}},
            "xAxis": {**_category_axis(_month_labels(months)), "boundaryGap": False},
            "yAxis": _value_axis(),
            "series": [
                {
                    "name": "Revenue",
                    "type": "line",
                    "smooth": True,
                    "showSymbol": False,
                    "lineStyle": {"width": 3, "color": NAVY},
                    "itemStyle": {"color": NAVY},
                    "areaStyle": {"color": NAVY, "opacity": 0.08},
                    "data": [m.revenue for m in months],
                },
                {
                    "name": "Invoice margin",
                    "type": "line",
                    "smooth": True,
                    "showSymbol": False,
                    "lineStyle": {"width": 2, "color": MUTED, "type": "dashed"},
                    "itemStyle": {"color": MUTED},
                    "data": [m.invoice_margin for m in months],
                },
                {
                    "name": "Spend",
                    "type": "line",
                    "smooth": True,
                    "showSymbol": False,
                    "lineStyle": {"width": 2, "color": RED},
                    "itemStyle": {"color": RED},
                    "data": [m.spend for m in months],
                },
            ],
        }
    )
    return chart


def roi_chart(months: list[MonthSummary]) -> Chart:
    """ROI by month. Losses are red; a month with no spend has no bar."""
    chart = _base("percent")
    chart.update(
        {
            "xAxis": _category_axis(_month_labels(months)),
            "yAxis": _value_axis(),
            "series": [
                {
                    "name": "ROI",
                    "type": "bar",
                    "barMaxWidth": 28,
                    "data": [_signed_bar(m.roi, [2, 2, 0, 0]) for m in months],
                }
            ],
        }
    )
    return chart


def channel_chart(channels: list[ChannelTotal]) -> Chart:
    """ROI by channel as horizontal bars, best at the top. Channels losing money are red."""
    ranked = [c for c in channels if c.roi is not None]
    top_down = list(reversed(ranked))  # ECharts draws the first category at the bottom
    chart = _base("percent")
    chart.update(
        {
            "tooltip": {**chart["tooltip"], "trigger": "item"},
            "xAxis": _value_axis(),
            "yAxis": {**_category_axis([c.name for c in top_down]), "axisLabel": {"color": NAVY}},
            "series": [
                {
                    "name": "ROI",
                    "type": "bar",
                    "barMaxWidth": 22,
                    "label": {"show": True, "position": "right", "color": NAVY},
                    "data": [_signed_bar(c.roi, [0, 2, 2, 0]) for c in top_down],
                }
            ],
        }
    )
    return chart
