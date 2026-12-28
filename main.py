"""Консольный интерфейс.

Примеры:
    python main.py "Hades"
    python main.py "https://store.steampowered.com/app/1145360/" --wait 200
    python main.py --demo
"""

import argparse
import os
import sys

from tracker.errors import InputError, TrackerError
from tracker.forecast import Report, days_text, money
from tracker.service import check_game, demo_report
from tracker.settings import load_key
from tracker.steam import SteamStore


def choose_game(found: list[tuple[int, str]]) -> int:
    """Показывает найденные игры и возвращает appid выбранной."""
    if len(found) == 1:
        return found[0][0]
    print("Найдено несколько игр:")
    for number, (_, name) in enumerate(found, start=1):
        print(f"  {number}. {name}")
    answer = input(f"Номер игры (1–{len(found)}), Enter — первая: ").strip() or "1"
    if not answer.isdecimal() or not 1 <= int(answer) <= len(found):
        raise InputError(f"Нужно число от 1 до {len(found)}.")
    return found[int(answer) - 1][0]


def print_report(report: Report) -> None:
    """Печатает отчёт в консоль."""
    game = report.game
    print(f"\n{game.name}  (на {report.today:%d.%m.%Y})")
    if game.is_free:
        print(f"\nСовет: {report.headline()}. {report.advice()}")
        return

    price = f"Сейчас: {money(game.price, game.currency)}"
    if game.discount:
        price += f"  (скидка {game.discount}%, без неё {money(game.regular, game.currency)})"
    print(price)
    if report.current_sale:
        print(f"Идёт распродажа «{report.current_sale.title}», "
              f"до {report.current_sale.end:%d.%m.%Y}")

    if report.results:
        print(f"\nСкидки на распродажах (источник: {report.source}):")
        for result in report.results:
            if result.record:
                paid = money(result.record.price, result.record.currency)
                print(f"  {result.sale.title:<16} -{result.discount}%   {paid}")
            else:
                print(f"  {result.sale.title:<16} без скидки")
    if report.lowest:
        print(f"Лучшая скидка: {report.lowest.discount}% — "
              f"{money(report.lowest.price, report.lowest.currency)}, "
              f"{report.lowest.day:%d.%m.%Y}")

    if report.forecasts:
        print("\nПрогноз:")
        for item in report.forecasts:
            mark = " (дата примерная)" if item.sale.is_estimate else ""
            print(f"  {item.sale.title:<16} через {days_text(item.days_left)}, "
                  f"с {item.sale.start:%d.%m.%Y}{mark}")
            print(f"      скидка около {item.discount}% (за год было {item.low}–{item.high}%), "
                  f"цена около {money(item.price, game.currency)}, надёжность: {item.confidence}")
    print(f"\nСовет: {report.headline()}. {report.advice()}")


def parse_args() -> argparse.Namespace:
    """Разбирает параметры командной строки."""
    parser = argparse.ArgumentParser(description="Стоит ли ждать распродажу в Steam?")
    parser.add_argument("game", nargs="?", default="", help="название игры или ссылка на неё")
    parser.add_argument("--wait", type=int, default=90, help="сколько дней вы готовы ждать")
    parser.add_argument("--country", default="ru", help="страна магазина, например ru или kz")
    parser.add_argument("--demo", action="store_true", help="пример на учебных данных")
    return parser.parse_args()


def main() -> int:
    """Запускает программу. Возвращает 0 при успехе и 1 при ошибке."""
    args = parse_args()
    try:
        if args.wait < 0:
            raise InputError("Число дней ожидания не может быть отрицательным.")
        if args.demo:
            print_report(demo_report(args.wait))
            return 0
        store = SteamStore(args.country)
        text = args.game or input("Какую игру ищем? ")
        appid = choose_game(store.search(text))
        api_key = os.environ.get("ITAD_API_KEY") or load_key()
        report, warnings = check_game(appid, store, api_key, args.wait)
        print_report(report)
        for warning in warnings:
            print(f"Предупреждение: {warning}")
        if not report.forecasts and not report.game.is_free:
            print("Подсказка: прошлые скидки можно ввести в окне программы, см. README.")
    except TrackerError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nОстановлено.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
