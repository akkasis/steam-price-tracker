"""Рисует иконку: линия цены со скидкой. Запуск: python installer/icon.py"""

import math
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 1024
FOLDER = Path(__file__).parent


def draw_icon() -> Image.Image:
    """Плавная линия опускается к золотой точке."""
    big = Image.new("RGBA", (SIZE * 2, SIZE * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    draw.rounded_rectangle((100, 100, 1948, 1948), radius=420, fill="#1D2421")
    for step in range(1401):
        x = 324 + step
        y = 1010 - 330 * math.cos(2 * math.pi * step / 1400)
        draw.ellipse((x - 46, y - 46, x + 46, y + 46), fill="#E8ECE4")
    draw.ellipse((1024 - 150, 1340 - 150, 1024 + 150, 1340 + 150), fill="#1D2421")
    draw.ellipse((1024 - 104, 1340 - 104, 1024 + 104, 1340 + 104), fill="#E6C583")
    return big.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    icon = draw_icon()
    icon.save(FOLDER / "icon.png")
    icon.save(FOLDER / "icon.ico", sizes=[(size, size) for size in (16, 32, 48, 64, 128, 256)])
    icon.save(FOLDER / "icon.icns")
