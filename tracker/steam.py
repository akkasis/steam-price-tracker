"""Получение текущих цен из магазина Steam."""

import re

import requests

from tracker.errors import InputError, LoadError, NotFoundError
from tracker.models import Game

SEARCH_URL = "https://store.steampowered.com/api/storesearch/"
DETAILS_URL = "https://store.steampowered.com/api/appdetails"
APP_LINK = re.compile(r"store\.steampowered\.com/app/(\d+)", re.IGNORECASE)
TIMEOUT = 15


def get_json(url: str, params: dict) -> dict | list:
    """Загружает JSON по адресу и превращает сетевые сбои в LoadError."""
    # В текст ошибок не попадает полный адрес: в нём может быть ключ API.
    host = url.split("/")[2]
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.Timeout:
        raise LoadError(f"{host} не ответил за {TIMEOUT} секунд. Попробуйте позже.") from None
    except requests.RequestException:
        raise LoadError(f"Нет связи с {host}. Проверьте интернет.") from None
    if response.status_code == 429:
        raise LoadError(f"{host}: слишком много запросов. Подождите несколько минут.")
    if response.status_code in (401, 403):
        raise LoadError(f"{host} отказал в доступе (код {response.status_code}). "
                        "Если это IsThereAnyDeal, проверьте ключ API.")
    if not response.ok:
        raise LoadError(f"{host} вернул ошибку {response.status_code}.")
    try:
        return response.json()
    except ValueError:
        raise LoadError(f"{host} прислал ответ, который не удалось разобрать.") from None


def extract_appid(text: str) -> int | None:
    """Достаёт номер игры из ссылки на магазин. Для обычного текста вернёт None."""
    match = APP_LINK.search(text)
    return int(match.group(1)) if match else None


class SteamStore:
    """Клиент открытых страниц магазина Steam. Ключ не нужен."""

    def __init__(self, country: str = "ru") -> None:
        if not re.fullmatch(r"[A-Za-z]{2}", country):
            raise InputError("Код страны состоит из двух латинских букв, например ru или kz.")
        self.country = country.lower()

    def search(self, text: str) -> list[tuple[int, str]]:
        """Ищет игры по названию или ссылке. Возвращает пары (appid, название)."""
        text = text.strip()
        if not text:
            raise InputError("Введите название игры или ссылку на неё в Steam.")
        appid = extract_appid(text)
        if appid is not None:
            return [(appid, self.get_game(appid).name)]
        data = get_json(SEARCH_URL, {"term": text, "cc": self.country, "l": "russian"})
        found = [(item["id"], item["name"]) for item in (data or {}).get("items", [])
                 if item.get("type") == "app"]
        if not found:
            raise NotFoundError(f"По запросу «{text}» ничего не найдено.")
        # Точное совпадение ставим первым, остальной порядок Steam сохраняем.
        found.sort(key=lambda pair: pair[1].casefold() != text.casefold())
        return found

    def get_game(self, appid: int) -> Game:
        """Загружает название и текущую цену игры."""
        data = get_json(DETAILS_URL, {"appids": appid, "cc": self.country, "l": "russian",
                                      "filters": "basic,price_overview"})
        return parse_game(appid, data)


def parse_game(appid: int, data: dict) -> Game:
    """Разбирает ответ Steam. Цены там в копейках, поэтому делим на 100."""
    entry = (data or {}).get(str(appid)) or {}
    if not entry.get("success"):
        raise NotFoundError("Steam не показывает эту игру в выбранной стране.")
    info = entry["data"]
    image = info.get("header_image", "")
    if info.get("is_free"):
        return Game(appid, info["name"], "", 0, 0, 0, image)
    price = info.get("price_overview")
    if not price:
        raise NotFoundError(f"У игры «{info['name']}» нет цены: она ещё не вышла "
                            "или не продаётся в выбранной стране.")
    return Game(appid, info["name"], price["currency"], price["initial"] / 100,
                price["final"] / 100, price["discount_percent"], image)
