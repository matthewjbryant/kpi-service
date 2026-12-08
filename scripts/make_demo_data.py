"""Write two years of made-up monthly sales, spend, and cost to data/demo/.

sales.csv includes 20% VAT, as a till or shop platform would export it. cost.csv is the
cost of the goods sold, ex VAT. The random numbers are seeded, so running this again
writes exactly the same files.
"""

import csv
import random
from datetime import date
from pathlib import Path

OUT = Path("data/demo")
VAT_RATE = 0.2

# channel: (typical monthly spend in GBP, typical revenue ex VAT per £1 of spend)
CHANNELS = {
    "paid_search": (12_000, 4.5),
    "paid_social": (8_500, 2.9),
    "email": (1_500, 11.0),
    "display": (4_500, 1.4),
}

# Cost of the goods sold as a share of revenue ex VAT, so a typical margin is about 42%
COST_SHARE = 0.58

# A retail year: quiet January, steady spring and summer, busy November and December
SEASON = [0.85, 0.85, 0.95, 1.0, 1.0, 1.05, 1.0, 0.95, 1.0, 1.05, 1.35, 1.45]


def month_starts(first: date, count: int) -> list[date]:
    """The first day of each of `count` months, starting at `first`."""
    return [
        date(first.year + (first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1, 1)
        for i in range(count)
    ]


def main() -> None:
    rng = random.Random(42)
    sales: list[tuple[str, str, int]] = []
    spend: list[tuple[str, str, int]] = []
    cost: list[tuple[str, str, int]] = []

    for i, month in enumerate(month_starts(date(2025, 1, 1), 24)):
        growth = 1 + 0.01 * i  # the business grows about 1% a month
        for channel, (base_spend, base_return) in CHANNELS.items():
            season = SEASON[month.month - 1]
            month_spend = round(base_spend * growth * season * rng.uniform(0.9, 1.1), -2)
            revenue = round(month_spend * base_return * rng.uniform(0.85, 1.15), -2)
            if channel == "display" and month == date(2026, 3, 1):
                month_spend, revenue = 0, 1200  # keep the zero-spend case from week 1
            month_cost = round(revenue * COST_SHARE * rng.uniform(0.94, 1.06), -1)
            gross = round(revenue * (1 + VAT_RATE))  # what the shop actually took, inc VAT
            sales.append((month.isoformat(), channel, int(gross)))
            spend.append((month.isoformat(), channel, int(month_spend)))
            cost.append((month.isoformat(), channel, int(month_cost)))

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("sales.csv", sales), ("spend.csv", spend), ("cost.csv", cost)):
        with (OUT / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "channel", "value"])
            writer.writerows(rows)
        print(f"Wrote {len(rows)} rows to {OUT / name}")


if __name__ == "__main__":
    main()
