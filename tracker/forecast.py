"""Главная логика: скидки на прошлых распродажах, прогноз и совет."""

from datetime import date, timedelta
from statistics import median

from tracker.calendar import SaleCalendar
from tracker.history import HistorySource
from tracker.models import Game, PriceRecord, Sale

SALES_IN_YEAR = 4
MIN_SALES = 2  # по одной распродаже прогноз не строим
# Если запись о скидке старше, считаем, что её окончание просто не попало в историю.
MAX_DISCOUNT_AGE = timedelta(days=30)


class SaleResult:
    """Что было с ценой игры на одной распродаже."""

    def __init__(self, sale: Sale, record: PriceRecord | None) -> None:
        self.sale = sale
        self.record = record  # самая выгодная запись или None, если скидки не было

    @property
    def discount(self) -> int:
        """Скидка в процентах, 0 — игра в распродаже не участвовала."""
        return self.record.discount if self.record else 0


class Forecast:
    """Прогноз цены на одну будущую распродажу."""

    def __init__(self, sale: Sale, days_left: int, discount: int, low: int, high: int,
                 price: float, saving: float, confidence: str, reason: str) -> None:
        self.sale = sale
        self.days_left = days_left
        self.discount = discount      # ожидаемая скидка, %
        self.low = low                # худшая и лучшая скидка за последний год
        self.high = high
        self.price = price            # ожидаемая цена
        self.saving = saving          # выгода по сравнению с ценой сейчас
        self.confidence = confidence
        self.reason = reason


def sale_results(history: list[PriceRecord], sales: list[Sale],
                 complete_until: date = date.max) -> list[SaleResult]:
    """Находит лучшую скидку игры на каждой распродаже.

    Распродажи раньше первой записи пропускаются: про них ничего не известно.
    После дня complete_until история неполная: там пропускаются и распродажи,
    во время которых цену не проверяли.
    """
    results = []
    for sale in sales:
        known = [record for record in history if record.day <= sale.end]
        if not known:
            continue
        inside = [record for record in known if record.day >= sale.start]
        is_complete = sale.start <= complete_until
        if not inside and not is_complete:
            continue
        before = [record for record in known if record.day < sale.start]
        # Скидка могла начаться чуть раньше распродажи и продолжиться на ней.
        if is_complete and before and sale.start - before[-1].day <= MAX_DISCOUNT_AGE:
            inside.append(before[-1])
        discounted = [record for record in inside if record.discount > 0]
        best = max(discounted, key=lambda record: record.discount, default=None)
        results.append(SaleResult(sale, best))
    return results


def make_forecast(game: Game, sale: Sale, results: list[SaleResult],
                  today: date) -> Forecast | None:
    """Прогнозирует скидку на распродаже sale. Если истории мало, возвращает None.

    Правило: берём скидку с последней такой же распродажи (зимняя — по зимней).
    Если её не было, берём медиану скидок за последние четыре распродажи.
    Если игра пропустила больше половины распродаж, скидки не ждём.
    """
    if len(results) < MIN_SALES or game.is_free:
        return None
    last_year = [result.discount for result in results[-SALES_IN_YEAR:]]
    same = [result for result in results if result.sale.season == sale.season]

    if same and same[-1].discount > 0:
        discount = same[-1].discount
        reason = f"такой она была на распродаже «{same[-1].sale.title}»"
    else:
        joined = [value for value in last_year if value > 0]
        # Нули в медиану не берём: иначе из «не было» и 35% вышло бы 18%.
        discount = round(median(joined)) if len(joined) * 2 >= len(last_year) else 0
        reason = (f"это её обычная скидка, она была на {len(joined)} "
                  f"из {len(last_year)} последних распродаж")

    price = round(game.regular * (100 - discount) / 100, 2)
    return Forecast(sale, (sale.start - today).days, discount,
                    min(last_year), max(last_year), price,
                    round(game.price - price, 2),
                    rate_confidence(discount, last_year), reason)


def rate_confidence(discount: int, last_year: list[int]) -> str:
    """Оценивает надёжность: насколько прогноз похож на скидки за последний год."""
    if len(last_year) < MIN_SALES:
        return "низкая"
    spread = max(abs(value - discount) for value in last_year)
    if spread <= 10:
        return "высокая" if len(last_year) > MIN_SALES else "средняя"
    return "средняя" if spread <= 25 else "низкая"


class Report:
    """Полный ответ программы по одной игре."""

    def __init__(self, game: Game, history: list[PriceRecord], source: HistorySource | None,
                 calendar: SaleCalendar, today: date, max_wait: int) -> None:
        self.game = game
        self.history = history
        self.source = source.title if source else "текущая проверка"
        self.today = today
        self.max_wait = max_wait
        self.current_sale = calendar.current(today)
        complete_until = source.complete_until if source else date.min
        self.results = sale_results(history, calendar.started(today), complete_until)
        # Последние завершённые распродажи: их скидки можно ввести вручную.
        self.past_sales = [sale for sale in calendar.started(today)
                           if sale is not self.current_sale][-SALES_IN_YEAR:]
        self.next_sale = next(calendar.upcoming(today))
        forecasts = [make_forecast(game, sale, self.results, today)
                     for sale in calendar.upcoming(today)]
        self.forecasts = [forecast for forecast in forecasts if forecast]

    @property
    def lowest(self) -> PriceRecord | None:
        """Запись с самой большой скидкой за всю известную историю."""
        discounted = [record for record in self.history if record.discount > 0]
        return max(discounted, key=lambda record: record.discount, default=None)

    @property
    def best_wait(self) -> Forecast | None:
        """Самый выгодный прогноз среди распродаж, которых пользователь готов ждать."""
        suitable = [forecast for forecast in self.forecasts
                    if forecast.days_left <= self.max_wait and forecast.saving > 0]
        return max(suitable, key=lambda forecast: forecast.saving, default=None)

    def headline(self) -> str:
        """Самый короткий ответ: два-три слова для заголовка."""
        if self.game.is_free:
            return "Игра бесплатная"
        if self.best_wait:
            return f"Подождите {days_text(self.best_wait.days_left)}"
        if not self.forecasts:
            return f"Сейчас скидка {self.game.discount}%" if self.game.discount else "Прогноза пока нет"
        if self.game.discount > 0:
            return "Берите сейчас"
        later = [forecast for forecast in self.forecasts if forecast.saving > 0]
        if later:
            return f"Скидка через {days_text(later[0].days_left)}"
        return "Ждать нет смысла"

    def advice(self) -> str:
        """Объяснение к заголовку: почему стоит ждать или покупать."""
        if self.game.is_free:
            return "Ждать распродажу не нужно."
        if not self.forecasts:
            return ("История цен пока слишком короткая, поэтому прогноза нет. "
                    f"Ближайшая распродажа — «{self.next_sale.title}», "
                    f"через {days_text((self.next_sale.start - self.today).days)}.")
        best = self.best_wait
        if best:
            return (f"На распродаже «{best.sale.title}» ожидается скидка {best.discount}%: "
                    f"{best.reason}. Экономия около {money(best.saving, self.game.currency)}.")
        later = [forecast for forecast in self.forecasts if forecast.saving > 0]
        if later:
            return (f"За срок ожидания ({days_text(self.max_wait)}) дешевле вряд ли станет. "
                    f"На распродаже «{later[0].sale.title}» через {days_text(later[0].days_left)} "
                    f"можно сэкономить около {money(later[0].saving, self.game.currency)}.")
        if self.game.discount > 0:
            return "По прогнозу на следующих распродажах дешевле не будет."
        return "На прошлых распродажах игра обычно не дешевела."


def build_report(game: Game, history: list[PriceRecord], source: HistorySource | None,
                 calendar: SaleCalendar, today: date, max_wait: int = 90) -> Report:
    """Добавляет к истории сегодняшнюю цену и собирает отчёт."""
    records = list(history)
    if not game.is_free:
        records.append(PriceRecord(today, game.price, game.discount, game.currency))
    return Report(game, records, source, calendar, today, max_wait)


def days_text(number: int) -> str:
    """Склоняет слово «день»: 1 день, 22 дня, 80 дней."""
    if number % 10 == 1 and number % 100 != 11:
        word = "день"
    elif number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        word = "дня"
    else:
        word = "дней"
    return f"{number} {word}"


def money(amount: float, currency: str) -> str:
    """Форматирует сумму: 1 234 ₽ или 12.49 USD."""
    if currency == "RUB":
        return f"{amount:,.0f} ₽".replace(",", " ")
    return f"{amount:,.2f} {currency}".replace(",", " ")
