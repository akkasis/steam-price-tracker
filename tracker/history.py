"""Источники истории цен.

У всех источников один метод load, поэтому программе всё равно,
откуда пришла история: с сайта или из файла.
"""

import gzip
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from tracker.errors import LoadError
from tracker.models import Game, PriceRecord, Sale
from tracker.settings import USER_DIR
from tracker.steam import get_json

LOCAL_FILE = USER_DIR / "my_history.json"
ARCHIVE_FILE = Path(__file__).parent.parent / "data" / "archive.json.gz"
ITAD_URL = "https://api.isthereanydeal.com"
ITAD_STEAM_ID = 61  # номер магазина Steam на IsThereAnyDeal
HISTORY_DAYS = 3 * 365


class HistorySource:
    """Базовый класс источника истории."""

    title = "источник"
    # До этого дня в истории есть каждое изменение: нет записи — не было скидки.
    # После него цену проверяли от случая к случаю, и пропуск ни о чём не говорит.
    complete_until = date.max

    def load(self, game: Game) -> list[PriceRecord]:
        """Возвращает записи о ценах от старых к новым."""
        raise NotImplementedError


class ItadHistory(HistorySource):
    """История цен Steam из официального API сайта IsThereAnyDeal."""

    title = "IsThereAnyDeal"

    def __init__(self, api_key: str, country: str) -> None:
        self.api_key = api_key
        self.country = country.upper()

    def load(self, game: Game) -> list[PriceRecord]:
        """Находит игру на IsThereAnyDeal и загружает историю за три года."""
        try:
            found = get_json(f"{ITAD_URL}/games/lookup/v1",
                             {"key": self.api_key, "appid": game.appid})
            if not found.get("found"):
                return []
            game_id = found["game"]["id"]
            records = self._load_country(game_id, self.country)
            if not records and self.country != "US":
                # Нет истории для страны: берём США. Валюта другая, но процент
                # скидки обычно одинаковый во всех странах, а прогнозу нужен он.
                records = self._load_country(game_id, "US")
            return records
        except (KeyError, TypeError, ValueError, AttributeError):
            raise LoadError("IsThereAnyDeal прислал данные в незнакомом формате.") from None

    def _load_country(self, game_id: str, country: str) -> list[PriceRecord]:
        since = (date.today() - timedelta(days=HISTORY_DAYS)).isoformat()
        rows = get_json(f"{ITAD_URL}/games/history/v2",
                        {"key": self.api_key, "id": game_id, "country": country,
                         "shops": ITAD_STEAM_ID, "since": f"{since}T00:00:00Z"})
        return parse_itad(rows)


def parse_itad(rows: list[dict]) -> list[PriceRecord]:
    """Разбирает ответ IsThereAnyDeal и сортирует записи по дате."""
    records = []
    for row in rows:
        deal = row.get("deal")
        if not deal:  # в этот момент игра не продавалась
            continue
        moment = datetime.fromisoformat(row["timestamp"])
        records.append((moment, PriceRecord(moment.date(), deal["price"]["amount"],
                                            deal["cut"], deal["price"]["currency"])))
    records.sort(key=lambda pair: pair[0])
    return [record for _, record in records]


class LocalHistory(HistorySource):
    """Собственная история: проверки цены и скидки, которые пользователь ввёл сам."""

    title = "собственные данные, прошлые цены посчитаны от сегодняшней"
    complete_until = date.min

    def __init__(self, path: Path = LOCAL_FILE) -> None:
        self.path = path

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise LoadError(f"Файл {self.path.name} повреждён: {error}")

    def load(self, game: Game) -> list[PriceRecord]:
        """Читает сохранённые записи этой игры в текущей валюте."""
        try:
            records = [PriceRecord.from_dict(row)
                       for row in self._read().get(str(game.appid), [])]
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise LoadError(f"Файл {self.path.name} повреждён: {error}")
        same_currency = [record for record in records if record.currency == game.currency]
        return sorted(same_currency, key=lambda record: record.day)

    def save(self, game: Game, today: date) -> None:
        """Запоминает сегодняшнюю цену. Повторная проверка за день заменяет запись."""
        self._write(game, [PriceRecord(today, game.price, game.discount, game.currency)])

    def save_past(self, game: Game, discounts: list[tuple[Sale, int]]) -> None:
        """Запоминает скидки прошлых распродаж, введённые пользователем.

        Прошлую цену пользователь не вводит, поэтому считаем её от нынешней.
        """
        self._write(game, [
            PriceRecord(sale.start, round(game.regular * (100 - discount) / 100, 2),
                        discount, game.currency) for sale, discount in discounts])

    def _write(self, game: Game, records: list[PriceRecord]) -> None:
        """Добавляет записи в файл и заменяет те, что были за те же дни."""
        data = self._read()
        days = [record.day.isoformat() for record in records]
        rows = [row for row in data.get(str(game.appid), [])
                if row["day"] not in days or row["currency"] != game.currency]
        data[str(game.appid)] = rows + [record.to_dict() for record in records]
        try:
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        except OSError as error:
            raise LoadError(f"Не удалось сохранить {self.path.name}: {error}")


class ArchiveHistory(HistorySource):
    """Скидки из открытого архива steamcozy-prices, дополненные своими данными.

    Архив лежит в data/archive.json.gz, поэтому ни ключ, ни интернет не нужны.
    Его обновляет tools/update_archive.py.
    """

    title = "открытый архив steamcozy-prices, прошлые цены посчитаны от сегодняшней"

    def __init__(self, local: LocalHistory, path: Path = ARCHIVE_FILE) -> None:
        self.local = local
        self.path = path

    def load(self, game: Game) -> list[PriceRecord]:
        """Возвращает скидки из архива вместе со своими записями.

        В архиве цены в долларах, но процент скидки почти всегда одинаков
        во всех странах. Поэтому берём процент и считаем цену от обычной.
        """
        try:
            archive = json.loads(gzip.decompress(self.path.read_bytes()))
            changes = archive["games"].get(str(game.appid), [])
            records = [PriceRecord(date.fromisoformat(day),
                                   round(game.regular * (100 - discount) / 100, 2),
                                   discount, game.currency) for day, discount in changes]
            self.complete_until = date.fromisoformat(archive["until"])
        except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError):
            raise LoadError("Не удалось прочитать архив скидок.") from None
        if not records:  # игры нет в архиве: дальше сработает LocalHistory
            return []
        return sorted(records + self.local.load(game), key=lambda record: record.day)
