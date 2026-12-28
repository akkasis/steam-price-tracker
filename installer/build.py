"""Собирает приложение в папку dist. Запуск из корня проекта: python installer/build.py"""

import sys

import PyInstaller.__main__

NAME = "SteamPriceTracker"


def build() -> None:
    """Запускает PyInstaller с файлами, которые нужны программе."""
    icon = "installer/icon.icns" if sys.platform == "darwin" else "installer/icon.ico"
    # app.py и tracker Streamlit читает как обычные файлы, поэтому кладём их целиком.
    files = ["app.py", "tracker", "static", ".streamlit", "data/sales.json", "data/demo.json",
             "data/archive.json.gz"]
    folders = {"app.py": ".", "data/sales.json": "data", "data/demo.json": "data",
               "data/archive.json.gz": "data"}
    options = ["desktop.py", f"--name={NAME}", "--windowed", "--noconfirm", "--clean",
               f"--icon={icon}", "--collect-all=streamlit", "--hidden-import=requests",
               "--osx-bundle-identifier=io.github.akkasis.steampricetracker"]
    options += [f"--add-data={file}:{folders.get(file, file)}" for file in files]
    PyInstaller.__main__.run(options)


if __name__ == "__main__":
    build()
