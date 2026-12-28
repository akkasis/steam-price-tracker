"""Связывает источники данных и прогноз. Этим модулем пользуются оба интерфейса."""

import json
from datetime import date
from pathlib import Path

from tracker.calendar import SaleCalendar
from tracker.errors import LoadError
from tracker.forecast import Report, build_report
from tracker.history import ArchiveHistory, HistorySource, ItadHistory, LocalHistory
from tracker.models import Game, PriceRecord
from tracker.steam import SteamStore

DEMO_FILE = Path(__file__).parent.parent / "data" / "demo.json"


def load_history(game: Game, sources: list[HistorySource]
                 ) -> tuple[list[PriceRecord], HistorySource | None, list[str]]:
    """Опрашивает источники по порядку и возвращает первую непустую историю.

    Сбой одного источника не останавливает программу: текст ошибки
    попадает в список предупреждений.
    """
    warnings = []
    for source in sources:
        try:
            records = source.load(game)
        except LoadError as error:
            warnings.append(str(error))
            continue
        if records:
            return records, source, warnings
    return [], None, warnings


def check_game(appid: int, store: SteamStore, api_key: str = "",
               max_wait: int = 90) -> tuple[Report, list[str]]:
    """Основной сценарий: цена, история, прогноз. Возвращает отчёт и предупреждения."""
    today = date.today()
    calendar = SaleCalendar.from_file()
    game = store.get_game(appid)
    local = LocalHistory()
    sources: list[HistorySource] = [ArchiveHistory(local), local]
    if api_key:
        sources.insert(0, ItadHistory(api_key, store.country))

    if game.is_free:
        return build_report(game, [], None, calendar, today, max_wait), []

    history, source, warnings = load_history(game, sources)
    try:
        local.save(game, today)
    except LoadError as error:
        warnings.append(str(error))
    return build_report(game, history, source, calendar, today, max_wait), warnings


class DemoHistory(HistorySource):
    """История вымышленной игры из data/demo.json."""

    title = "учебные данные"

    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    def load(self, game: Game) -> list[PriceRecord]:
        """Превращает строки файла в записи о ценах."""
        return [PriceRecord.from_dict(row) for row in self.rows]


def demo_report(max_wait: int = 90) -> Report:
    """Отчёт по вымышленной игре из data/demo.json: без интернета и ключа."""
    try:
        data = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
        game = Game(**data["game"])
        source = DemoHistory(data["history"])
        history = source.load(game)
        today = date.fromisoformat(data["today"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LoadError(f"Не удалось прочитать учебные данные: {error}")
    return build_report(game, history, source, SaleCalendar.from_file(), today, max_wait)
