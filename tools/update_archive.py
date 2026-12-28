"""Обновляет data/archive.json.gz: скидки популярных игр из открытого архива.

Запуск из корня проекта (нужен git, скачивается около 100 МБ):
    python tools/update_archive.py

Источник: https://github.com/scos-lab/steamcozy-prices (лицензия MIT).
Там дважды в день сохраняют таблицу цен Steam. Мы оставляем только дни,
когда скидка в магазине США изменилась, поэтому файл получается маленьким.
"""

import csv
import gzip
import json
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

SOURCE = "https://github.com/scos-lab/steamcozy-prices"
RESULT = Path(__file__).parent.parent / "data" / "archive.json.gz"


def read_rows(folder: Path) -> Iterator[tuple[str, str, int]]:
    """Генератор: день, номер игры и скидка из всех таблиц по порядку."""
    for path in sorted(folder.glob("data/*/*.csv")):
        with path.open(encoding="utf-8") as file:
            for row in csv.DictReader(file):
                paid = row["initial"] not in ("", "0")
                if paid and row.get("cc", "us") == "us":
                    yield path.name[:10], row["appid"], int(row["discount_pct"] or 0)


def collect_changes(rows: Iterator[tuple[str, str, int]]) -> dict:
    """Оставляет для каждой игры только изменения скидки."""
    games: dict[str, list] = {}
    until = ""
    for day, appid, discount in rows:
        until = day
        changes = games.setdefault(appid, [])
        if not changes or changes[-1][1] != discount:
            changes.append([day, discount])
    return {"source": SOURCE, "until": until, "games": games}


def main() -> None:
    """Скачивает архив во временную папку и сохраняет выжимку."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", SOURCE, folder], check=True)
        archive = collect_changes(read_rows(Path(folder)))
    text = json.dumps(archive, separators=(",", ":"))
    RESULT.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print(f"Игр: {len(archive['games'])}, данные по {archive['until']}")


if __name__ == "__main__":
    main()
