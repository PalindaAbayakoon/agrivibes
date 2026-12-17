"""Reads the made-up price files that ship inside the package."""

import csv
from dataclasses import dataclass
from pathlib import Path

DATA = Path(__file__).parent / "data"
NOTE = "Made-up teaching data, not real market prices."


@dataclass(frozen=True)
class WeeklyPrice:
    variety: str
    week_start: str  # ISO date of the Monday the week starts
    price_lkr_per_kg: float


@dataclass(frozen=True)
class GuaranteedPrice:
    variety: str
    season: str
    price_lkr_per_kg: float


def load_prices(path: Path = DATA / "prices.csv") -> list[WeeklyPrice]:
    """Every weekly price, oldest week first."""
    with path.open(newline="", encoding="utf-8") as file:
        rows = [WeeklyPrice(r["variety"], r["week_start"], float(r["price_lkr_per_kg"])) for r in csv.DictReader(file)]
    return sorted(rows, key=lambda row: row.week_start)


def load_guaranteed(path: Path = DATA / "guaranteed_prices.csv") -> list[GuaranteedPrice]:
    """The guaranteed price for each variety."""
    with path.open(newline="", encoding="utf-8") as file:
        return [
            GuaranteedPrice(r["variety"], r["season"], float(r["guaranteed_price_lkr_per_kg"]))
            for r in csv.DictReader(file)
        ]