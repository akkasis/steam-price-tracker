"""Календарь сезонных распродаж Steam."""

import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

from tracker.errors import LoadError
from tracker.models import SEASON_NAMES, Sale

SALES_FILE = Path(__file__).parent.parent / "data" / "sales.json"

# Ровно 52 недели: распродажа попадёт на тот же день недели, что и год назад.
ONE_YEAR = timedelta(weeks=52)


class SaleCalendar:
    """Хранит распродажи и отвечает, какая идёт сейчас и какая будет дальше."""

    def __init__(self, sales: list[Sale]) -> None:
        self.sales = sorted(sales, key=lambda sale: sale.start)

    @classmethod
    def from_file(cls, path: Path = SALES_FILE) -> "SaleCalendar":
        """Читает календарь из JSON-файла."""
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            sales = [Sale(row["season"], date.fromisoformat(row["start"]),
                          date.fromisoformat(row["end"])) for row in rows]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise LoadError(f"Не удалось прочитать календарь распродаж {path.name}: {error}")
        return cls(sales)

    def current(self, today: date) -> Sale | None:
        """Возвращает распродажу, которая идёт сегодня, или None."""
        for sale in self.sales:
            if sale.is_active(today):
                return sale
        return None

    def started(self, today: date) -> list[Sale]:
        """Распродажи, которые уже начались (прошедшие и текущая)."""
        return [sale for sale in self.sales if sale.start <= today]

    def upcoming(self, today: date) -> Iterator[Sale]:
        """Генератор: по одной ближайшей распродаже для каждого сезона.

        Если Valve ещё не объявила даты сезона, берём прошлогодние
        и сдвигаем на 52 недели. Такая распродажа помечается is_estimate.
        """
        found = []
        for season in SEASON_NAMES:
            of_season = [sale for sale in self.sales if sale.season == season]
            future = [sale for sale in of_season if sale.start > today]
            if future:
                found.append(future[0])
            elif of_season:
                last = of_season[-1]
                start, end = last.start, last.end
                while start <= today:
                    start, end = start + ONE_YEAR, end + ONE_YEAR
                found.append(Sale(season, start, end, is_estimate=True))
        yield from sorted(found, key=lambda sale: sale.start)
