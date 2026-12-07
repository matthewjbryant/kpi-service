"""Write two years of made-up monthly sales and spend to data/demo/.

The random numbers are seeded, so running this again writes exactly the same files.
"""

import csv
import random
from datetime import date
from pathlib import Path

OUT = Path("data/demo")

# channel: (typical monthly spend in GBP, typical ROAS)
CHANNELS = {
    "paid_search": (12_000, 4.5),
    "paid_social": (8_500, 2.9),
    "email": (1_500, 11.0),
    "display": (4_500, 1.4),
}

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

    for i, month in enumerate(month_starts(date(2025, 1, 1), 24)):
        growth = 1 + 0.01 * i  # the business grows about 1% a month
        for channel, (base_spend, base_roas) in CHANNELS.items():
            season = SEASON[month.month - 1]
            month_spend = round(base_spend * growth * season * rng.uniform(0.9, 1.1), -2)
            month_roas = base_roas * rng.uniform(0.85, 1.15)
            revenue = round(month_spend * month_roas, -2)
            if channel == "display" and month == date(2026, 3, 1):
                month_spend, revenue = 0, 1200  # keep the zero-spend case from week 1
            sales.append((month.isoformat(), channel, int(revenue)))
            spend.append((month.isoformat(), channel, int(month_spend)))

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("sales.csv", sales), ("spend.csv", spend)):
        with (OUT / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "channel", "value"])
            writer.writerows(rows)
        print(f"Wrote {len(rows)} rows to {OUT / name}")


if __name__ == "__main__":
    main()
