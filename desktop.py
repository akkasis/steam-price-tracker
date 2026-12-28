"""Запуск программы в отдельном окне. Из этого файла собираются установщики.

python desktop.py          открыть окно
python desktop.py --check  проверить сборку без окна (код 0 — всё работает)
"""

import multiprocessing
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

# В собранном приложении файлы программы лежат во временной папке _MEIPASS.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
USER_DIR = Path.home() / ".steam-price-tracker"
LOG_FILE = USER_DIR / "app.log"
START_TIMEOUT = 90


def prepare() -> None:
    """Готовит папку пользователя и журнал. Нужно и окну, и серверу."""
    USER_DIR.mkdir(exist_ok=True)
    os.environ["STEAM_TRACKER_HOME"] = str(USER_DIR)
    os.chdir(ROOT)  # здесь Streamlit ищет .streamlit/config.toml
    sys.path.insert(0, str(ROOT))
    if sys.stdout is None or sys.stderr is None:  # у оконной программы нет консоли
        sys.stdout = sys.stderr = open(LOG_FILE, "a", encoding="utf-8", buffering=1)


def serve(port: int) -> None:
    """Запускает Streamlit. Работает в отдельном процессе, пока открыто окно."""
    prepare()
    from streamlit.web import bootstrap

    options = {
        "global.developmentMode": False,
        "server.address": "127.0.0.1",  # программа видна только на этом компьютере
        "server.port": port,
        "server.headless": True,
        "server.fileWatcherType": "none",
    }
    bootstrap.load_config_options(flag_options=options)
    bootstrap.run(str(ROOT / "app.py"), False, [], options)


def free_port() -> int:
    """Просит у системы любой свободный порт."""
    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))
        return connection.getsockname()[1]


def wait_ready(url: str, server: multiprocessing.Process) -> bool:
    """Ждёт, пока сервер ответит. False — если он упал или не успел."""
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline and server.is_alive():
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def check_page() -> bool:
    """Открывает страницу с учебным примером без окна и ищет ошибки."""
    from streamlit.testing.v1 import AppTest

    page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    page.toggle[0].set_value(True).run()
    return not page.exception and len(page.table) == 1


def main() -> int:
    """Поднимает сервер, открывает окно и закрывает сервер вместе с ним."""
    prepare()
    url = f"http://127.0.0.1:{(port := free_port())}"
    server = multiprocessing.Process(target=serve, args=(port,), daemon=True)
    server.start()
    try:
        ready = wait_ready(url, server)
        if "--check" in sys.argv:
            page_ok = check_page()
            print(f"Сервер: {ready}, страница: {page_ok}")
            return 0 if ready and page_ok else 1

        import webview

        look = {"width": 1000, "height": 900, "min_size": (380, 560),
                "background_color": "#1D2421"}
        if ready:
            webview.create_window("Steam Price Tracker", url, text_select=True, **look)
        else:
            webview.create_window("Steam Price Tracker", html=(
                "<body style='background:#1D2421;color:#E8ECE4;font:18px sans-serif;padding:3em'>"
                "Программа не запустилась. Закройте окно и откройте её снова. "
                f"Подробности в файле {LOG_FILE}</body>"), **look)
        webview.start()
        return 0
    finally:
        server.terminate()
        server.join(10)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
