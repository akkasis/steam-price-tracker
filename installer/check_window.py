"""Проверяет снимок экрана: открылось ли окно и загрузилась ли в нём страница.

Запуск: python installer/check_window.py window.png
"""

import sys

from PIL import Image

BACKGROUND = (0x1D, 0x24, 0x21)  # фон окна
FIELD = (0x28, 0x31, 0x2D)       # поле ввода: появляется, только когда страница загрузилась
TOLERANCE = 5                    # система может немного менять цвета


def share(image: Image.Image, color: tuple[int, int, int]) -> float:
    """Доля снимка в процентах, закрашенная цветом color."""
    pixels = image.width * image.height
    found = sum(count for count, pixel in image.getcolors(pixels)
                if all(abs(a - b) <= TOLERANCE for a, b in zip(pixel, color)))
    return 100 * found / pixels


if __name__ == "__main__":
    screen = Image.open(sys.argv[1]).convert("RGB")
    window, field = share(screen, BACKGROUND), share(screen, FIELD)
    print(f"Экран {screen.size}, окно {window:.1f}%, поле ввода {field:.2f}%")
    sys.exit(0 if window > 10 and field > 0.3 else 1)
