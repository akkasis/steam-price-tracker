"""Классы, описывающие данные: игра, запись о цене, распродажа."""

from datetime import date

SEASON_NAMES = {
    "spring": "Весенняя",
    "summer": "Летняя",
    "autumn": "Осенняя",
    "winter": "Зимняя",
}


class Game:
    """Игра и её текущая цена в Steam."""

    def __init__(self, appid: int, name: str, currency: str,
                 regular: float, price: float, discount: int, image: str = "") -> None:
        self.appid = appid
        self.name = name
        self.currency = currency
        self.regular = regular    # цена без скидки
        self.price = price        # цена сейчас
        self.discount = discount  # скидка сейчас, %
        self.image = image        # адрес обложки

    @property
    def is_free(self) -> bool:
        """Бесплатна ли игра."""
        return self.regular == 0


class PriceRecord:
    """Запись истории: с этого дня игра стоила price со скидкой discount."""

    def __init__(self, day: date, price: float, discount: int, currency: str) -> None:
        self.day = day
        self.price = price
        self.discount = discount
        self.currency = currency

    def to_dict(self) -> dict:
        """Превращает запись в словарь для JSON."""
        return {"day": self.day.isoformat(), "price": self.price,
                "discount": self.discount, "currency": self.currency}

    @classmethod
    def from_dict(cls, data: dict) -> "PriceRecord":
        """Создаёт запись из словаря, прочитанного из JSON."""
        return cls(date.fromisoformat(data["day"]), float(data["price"]),
                   int(data["discount"]), data["currency"])


class Sale:
    """Сезонная распродажа Steam."""

    def __init__(self, season: str, start: date, end: date,
                 is_estimate: bool = False) -> None:
        self.season = season
        self.start = start
        self.end = end
        self.is_estimate = is_estimate  # True, если Valve ещё не назвала даты

    @property
    def title(self) -> str:
        """Название для человека, например «Зимняя 2026»."""
        return f"{SEASON_NAMES[self.season]} {self.start.year}"

    def is_active(self, day: date) -> bool:
        """Идёт ли распродажа в указанный день."""
        return self.start <= day <= self.end
