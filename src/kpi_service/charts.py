"""ECharts chart definitions, built in Python.

Each function returns a plain dict that the page hands to ECharts unchanged.
Python decides what every chart shows; the browser only draws it.
"""

from collections.abc import Mapping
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


# ---------- Charts that Claude asks for (week 12) ----------

MEASURE_NAMES = {
    "revenue": "Revenue ex VAT",
    "invoice_margin": "Invoice margin",
    "spend": "Marketing spend",
    "roi": "ROI",
}
SERIES_COLOURS = [NAVY, RED, "#10A9B0", "#E0A33E"]  # navy, red, teal, and amber


def _measure_value(row: MonthSummary | ChannelTotal, measure: str) -> float | None:
    """One measure from a month or a channel total, by name."""
    values: dict[str, float | None] = {
        "revenue": row.revenue,
        "invoice_margin": row.invoice_margin,
        "spend": row.spend,
        "roi": row.roi,
    }
    return values[measure]


def _format_for(measure: str) -> str:
    return "percent" if measure == "roi" else "money"


def month_chart(kind: str, measure: str, lines: Mapping[str, list[MonthSummary]]) -> Chart:
    """One measure by month, with one series for each entry in lines.

    kind is "line", "bar", or "stacked_bar". The assistant checks the choices first.
    """
    months = sorted({m.month for rows in lines.values() for m in rows})
    series: list[Chart] = []
    for i, (name, rows) in enumerate(lines.items()):
        colour = SERIES_COLOURS[i % len(SERIES_COLOURS)]
        by_month = {m.month: _measure_value(m, measure) for m in rows}
        values = [by_month.get(month) for month in months]
        one: Chart = {
            "name": name,
            "type": "line" if kind == "line" else "bar",
            "itemStyle": {"color": colour},
            "data": [None if v is None else round(v, 4) for v in values],
        }
        if kind == "line":
            one.update(
                {"smooth": True, "showSymbol": False, "lineStyle": {"width": 3, "color": colour}}
            )
        else:
            one["barMaxWidth"] = 28
        if kind == "stacked_bar":
            one["stack"] = "total"
        series.append(one)

    chart = _base(_format_for(measure))
    chart.update(
        {
            "legend": {"top": 0, "left": 0, "icon": "roundRect", "textStyle": {"color": NAVY}},
            "xAxis": {
                **_category_axis([d.strftime("%b %Y") for d in months]),
                "boundaryGap": kind != "line",
            },
            "yAxis": _value_axis(),
            "series": series,
        }
    )
    return chart


def channel_measure_chart(measure: str, channels: list[ChannelTotal]) -> Chart:
    """One measure for each channel as horizontal bars, largest at the top. Losses are red."""
    # Smallest first, because ECharts draws the first category at the bottom
    ranked = sorted(
        (c for c in channels if _measure_value(c, measure) is not None),
        key=lambda c: _measure_value(c, measure) or 0.0,
    )
    chart = _base(_format_for(measure))
    chart.update(
        {
            "tooltip": {**chart["tooltip"], "trigger": "item"},
            "xAxis": _value_axis(),
            "yAxis": _category_axis([c.name for c in ranked]),
            "series": [
                {
                    "name": MEASURE_NAMES[measure],
                    "type": "bar",
                    "barMaxWidth": 22,
                    "label": {"show": True, "position": "right", "color": NAVY},
                    "data": [_signed_bar(_measure_value(c, measure), [0, 2, 2, 0]) for c in ranked],
                }
            ],
        }
    )
    return chart
