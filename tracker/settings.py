"""Папка с личными данными пользователя и сохранённый ключ IsThereAnyDeal."""

import json
import os
from pathlib import Path

from tracker.errors import LoadError

# Установленное приложение задаёт свою папку: внутри программы писать нельзя,
# а при обновлении файлы оттуда пропали бы.
USER_DIR = Path(os.environ.get("STEAM_TRACKER_HOME")
                or Path(__file__).parent.parent / "data")
SETTINGS_FILE = USER_DIR / "settings.json"


def load_key(path: Path = SETTINGS_FILE) -> str:
    """Возвращает сохранённый ключ или пустую строку."""
    try:
        return str(json.loads(path.read_text(encoding="utf-8"))["itad_api_key"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def save_key(key: str, path: Path = SETTINGS_FILE) -> None:
    """Сохраняет ключ. Пустой ключ удаляет файл."""
    try:
        if not key:
            path.unlink(missing_ok=True)
            return
        path.touch(mode=0o600)  # на macOS и Linux файл прочитает только владелец
        path.write_text(json.dumps({"itad_api_key": key}), encoding="utf-8")
    except OSError as error:
        raise LoadError(f"Не удалось сохранить ключ: {error}") from None
