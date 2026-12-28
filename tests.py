"""Проверки через assert. Запуск: python tests.py (интернет не нужен)."""

import tempfile
from datetime import date
from pathlib import Path

import requests

from tracker import steam
from tracker.calendar import SaleCalendar
from tracker.errors import InputError, LoadError, NotFoundError
from tracker.forecast import (build_report, days_text, make_forecast, money,
                              rate_confidence, sale_results)
from tracker.history import ArchiveHistory, HistorySource, LocalHistory, parse_itad
from tracker.models import Game, PriceRecord, Sale
from tracker.service import demo_report, load_history
from tracker.settings import load_key, save_key
from tracker.steam import SteamStore, extract_appid, get_json, parse_game

# Сокращённый настоящий ответ Steam по игре Hades от 28.12.2026.
HADES = {"1145360": {"success": True, "data": {
    "name": "Hades", "is_free": False,
    "price_overview": {"currency": "RUB", "initial": 88000, "final": 22000,
                       "discount_percent": 75}}}}


def raises(error_type: type, function, *args) -> bool:
    """Проверяет, что вызов функции завершается ошибкой нужного типа."""
    try:
        function(*args)
    except error_type:
        return True
    return False


def make_game(price: float = 1000, discount: int = 0) -> Game:
    """Игра с обычной ценой 1000 ₽."""
    return Game(1, "Тест", "RUB", 1000, price, discount)


def record(day: str, discount: int) -> PriceRecord:
    """Запись о цене игры с обычной ценой 1000 ₽."""
    return PriceRecord(date.fromisoformat(day), 1000 * (100 - discount) / 100, discount, "RUB")


class FakeSource(HistorySource):
    """Источник с заранее заданным ответом или ошибкой."""

    def __init__(self, answer: list[PriceRecord] | LoadError) -> None:
        self.answer = answer

    def load(self, game: Game) -> list[PriceRecord]:
        if isinstance(self.answer, LoadError):
            raise self.answer
        return self.answer


class FakeResponse:
    """Ответ сервера с нужным кодом."""

    def __init__(self, status_code: int, body: object = None) -> None:
        self.status_code = status_code
        self.ok = status_code < 400
        self.body = body

    def json(self) -> object:
        if self.body is None:
            raise ValueError("не JSON")
        return self.body


def test_normal() -> None:
    """Обычный сценарий: до зимней распродажи 20 дней, в прошлую зиму было −50%."""
    report = demo_report()
    best = report.best_wait
    assert best.sale.season == "winter"
    assert (best.days_left, best.discount, best.price, best.saving) == (20, 50, 600, 600)
    assert best.confidence == "высокая"
    assert "скидка 50%" in report.advice() and "600 ₽" in report.advice()
    assert report.headline() == "Подождите 20 дней"
    assert demo_report(max_wait=10).best_wait is None
    assert demo_report(max_wait=10).headline() == "Скидка через 20 дней"


def test_steam_answers() -> None:
    """Разбор ответа Steam: цена, бесплатная игра, игра без цены."""
    game = parse_game(1145360, HADES)
    assert (game.name, game.price, game.regular, game.discount) == ("Hades", 220, 880, 75)
    free = parse_game(5, {"5": {"success": True, "data": {"name": "F2P", "is_free": True}}})
    assert free.is_free
    calendar = SaleCalendar.from_file()
    assert "бесплатная" in build_report(free, [], None, calendar, date(2026, 12, 28)).headline()
    assert raises(NotFoundError, parse_game, 5, {"5": {"success": False}})
    assert raises(NotFoundError, parse_game, 5, None)
    assert raises(NotFoundError, parse_game, 5,
                  {"5": {"success": True, "data": {"name": "Скоро", "is_free": False}}})


def test_links() -> None:
    """Номер игры берётся только из ссылки на магазин."""
    assert extract_appid("https://store.steampowered.com/app/1145360/Hades/") == 1145360
    assert extract_appid("2048") is None
    assert extract_appid("https://example.com/app/10") is None


def test_calendar() -> None:
    """Границы распродажи и даты, которых ещё нет в календаре."""
    calendar = SaleCalendar.from_file()
    assert calendar.current(date(2026, 12, 17)).season == "winter"
    assert calendar.current(date(2027, 1, 4)).season == "winter"
    assert calendar.current(date(2027, 1, 5)) is None
    upcoming = list(calendar.upcoming(date(2026, 12, 28)))
    assert [sale.season for sale in upcoming] == ["spring", "summer", "autumn", "winter"]
    assert [sale.is_estimate for sale in upcoming] == [False, False, True, True]
    assert upcoming[2].start == date(2027, 9, 30)
    assert all(sale.start > date(2035, 1, 1) for sale in calendar.upcoming(date(2035, 1, 1)))
    assert raises(LoadError, SaleCalendar.from_file, Path("нет_такого_файла.json"))


def test_sale_results() -> None:
    """Скидка до начала, игра без скидки, распродажа до начала истории."""
    sales = [Sale("summer", date(2025, 6, 26), date(2025, 7, 10)),
             Sale("winter", date(2025, 12, 18), date(2026, 1, 5))]
    early = sale_results([record("2025-06-20", 40), record("2025-07-10", 0)], sales)
    assert [result.discount for result in early] == [40, 0]
    assert len(sale_results([record("2025-08-01", 0)], sales)) == 1
    assert sale_results([], sales) == []
    # Редкие собственные проверки: летом цену не смотрели, поэтому лето неизвестно.
    rare = [record("2025-06-01", 0), record("2025-12-20", 60)]
    assert len(sale_results(rare, sales, complete_until=date(2025, 6, 10))) == 1


def test_forecast_rules() -> None:
    """Скидка того же сезона, запасное правило, нехватка истории, надёжность."""
    summer = Sale("summer", date(2025, 6, 26), date(2025, 7, 10))
    winter = Sale("winter", date(2025, 12, 18), date(2026, 1, 5))
    next_winter = Sale("winter", date(2026, 12, 17), date(2027, 1, 4))
    today = date(2026, 12, 7)
    results = sale_results([record("2025-06-26", 30), record("2025-07-10", 0),
                            record("2025-12-18", 60)], [summer, winter])
    assert make_forecast(make_game(), next_winter, results, today).discount == 60
    next_autumn = Sale("autumn", date(2027, 9, 30), date(2027, 10, 7))
    assert make_forecast(make_game(), next_autumn, results, today).discount == 45
    assert make_forecast(make_game(), next_winter, results[:1], today) is None
    # Один раз из двух скидки не было: ждём обычные 35%, а не среднее 18%.
    half = sale_results([record("2025-06-01", 0), record("2025-12-18", 35)], [summer, winter])
    guess = make_forecast(make_game(), next_autumn, half, today)
    assert (guess.discount, guess.confidence) == (35, "низкая")
    # Сейчас дешевле, чем ожидается: экономия отрицательная, ждать не советуем.
    assert make_forecast(make_game(250, 75), next_winter, results, today).saving < 0
    assert rate_confidence(50, [50, 50, 45, 50]) == "высокая"
    assert rate_confidence(50, [30, 50, 50]) == "средняя"
    assert rate_confidence(50, [0, 50, 50]) == "низкая"
    assert rate_confidence(50, [50]) == "низкая"
    assert rate_confidence(50, [50, 50]) == "средняя"  # двух распродаж мало для высокой


def test_itad() -> None:
    """Разбор истории: сортировка по времени и пропуск пустых записей."""
    def row(moment: str, cut: int) -> dict:
        return {"timestamp": moment, "shop": {"id": 61, "name": "Steam"},
                "deal": {"price": {"amount": 100 - cut, "currency": "USD"}, "cut": cut}}
    records = parse_itad([row("2026-01-05T19:00:00+01:00", 0),
                          {"timestamp": "2025-12-30T00:00:00+01:00", "deal": None},
                          row("2025-12-18T19:00:00+01:00", 75)])
    assert [item.discount for item in records] == [75, 0]
    assert records[0].day == date(2025, 12, 18)
    assert parse_itad([]) == []


def test_local_history() -> None:
    """Сохранение наблюдений, повтор за день и повреждённый файл."""
    with tempfile.TemporaryDirectory() as folder:
        local = LocalHistory(Path(folder) / "history.json")
        assert local.load(make_game()) == []
        local.save(make_game(), date(2026, 12, 1))
        local.save(make_game(500, 50), date(2026, 12, 1))
        local.save(make_game(), date(2026, 12, 2))
        assert [item.discount for item in local.load(make_game())] == [50, 0]
        local.path.write_text("{сломано", encoding="utf-8")
        assert raises(LoadError, local.load, make_game())


def test_past_sales() -> None:
    """Скидки, введённые вручную, дают прогноз без ключа."""
    calendar, today = SaleCalendar.from_file(), date(2026, 12, 28)
    empty = build_report(make_game(), [], None, calendar, today)
    assert [sale.title for sale in empty.past_sales] == [
        "Зимняя 2025", "Весенняя 2026", "Летняя 2026", "Осенняя 2026"]
    assert not empty.forecasts
    with tempfile.TemporaryDirectory() as folder:
        local = LocalHistory(Path(folder) / "history.json")
        local.save(make_game(), today)
        local.save_past(make_game(), list(zip(empty.past_sales, [60, 0, 70, 70])))
        report = build_report(make_game(), local.load(make_game()), local, calendar, today)
        assert [result.discount for result in report.results] == [60, 0, 70, 70, 0]
        assert report.forecasts[1].discount == 70  # лето по лету
        local.save_past(make_game(), [(empty.past_sales[0], 65)])  # исправление
        assert local.load(make_game())[0].discount == 65


def test_archive() -> None:
    """Архив даёт прогноз без ключа, а его устаревание не считается отсутствием скидки."""
    calendar, today = SaleCalendar.from_file(), date(2026, 12, 28)
    game = parse_game(1145360, HADES)
    with tempfile.TemporaryDirectory() as folder:
        archive = ArchiveHistory(LocalHistory(Path(folder) / "history.json"))
        history = archive.load(game)
        report = build_report(game, history, archive, calendar, today)
        assert [(item.sale.title, item.discount) for item in report.results] == [
            ("Осенняя 2026", 75), ("Зимняя 2026", 75)]
        assert report.forecasts[0].price == 220 and report.headline() == "Берите сейчас"
        # В мае 2028 архив уже старый: распродажи после его конца неизвестны.
        late = build_report(game, history, archive, calendar, date(2028, 5, 1))
        assert [item.sale.title for item in late.results] == ["Осенняя 2026", "Зимняя 2026"]
        assert archive.load(make_game()) == []  # игры с номером 1 в архиве нет
        broken = ArchiveHistory(archive.local, Path(folder) / "нет.gz")
        assert raises(LoadError, broken.load, game)


def test_saved_key() -> None:
    """Ключ сохраняется, удаляется, а повреждённый файл не ломает программу."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "settings.json"
        assert load_key(path) == ""
        save_key("abc", path)
        assert load_key(path) == "abc"
        save_key("", path)
        assert load_key(path) == "" and not path.exists()
        path.write_text("[]", encoding="utf-8")
        assert load_key(path) == ""


def test_sources_order() -> None:
    """Если первый источник сломан, используется следующий."""
    good = FakeSource([record("2025-12-18", 50)])
    records, source, warnings = load_history(make_game(), [FakeSource(LoadError("сбой")), good])
    assert len(records) == 1 and source is good and warnings == ["сбой"]
    assert load_history(make_game(), [FakeSource([])]) == ([], None, [])


def test_errors() -> None:
    """Ошибочный ввод, сбои сети и порядок результатов поиска."""
    store = SteamStore("ru")
    assert raises(InputError, store.search, "   ")
    assert raises(InputError, SteamStore, "russia")

    original = requests.get
    secret = "секретный-ключ"
    try:
        for code in (403, 429, 500):
            steam.requests.get = lambda *args, code=code, **kwargs: FakeResponse(code)
            assert raises(LoadError, get_json, "https://example.com/a", {})
        steam.requests.get = lambda *args, **kwargs: FakeResponse(200)
        assert raises(LoadError, get_json, "https://example.com/a", {})
        steam.requests.get = lambda *args, **kwargs: FakeResponse(200, {"total": 0, "items": []})
        assert raises(NotFoundError, store.search, "такой игры нет")

        items = [{"type": "app", "id": 1, "name": "Hades II"},
                 {"type": "app", "id": 2, "name": "Hades"}]
        steam.requests.get = lambda *args, **kwargs: FakeResponse(200, {"items": items})
        assert store.search("hades")[0] == (2, "Hades")  # точное совпадение первое

        def broken(*args, **kwargs):
            raise requests.ConnectionError(f"https://example.com/a?key={secret}")
        steam.requests.get = broken
        try:
            get_json("https://example.com/a", {"key": secret})
        except LoadError as error:
            assert secret not in str(error)
    finally:
        steam.requests.get = original


def test_money() -> None:
    """Формат сумм и склонение дней."""
    assert [days_text(number) for number in (1, 2, 5, 11, 12, 21, 80)] == [
        "1 день", "2 дня", "5 дней", "11 дней", "12 дней", "21 день", "80 дней"]
    assert money(1234, "RUB") == "1 234 ₽"
    assert money(12.5, "USD") == "12.50 USD"


if __name__ == "__main__":
    tests = [value for name, value in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__doc__}")
    print(f"\nВсе проверки пройдены: {len(tests)}")
