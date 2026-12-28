"""Рисует линию цены: чем больше скидка, тем глубже линия опускается."""

from tracker.forecast import Report, money
from tracker.models import Sale

SEASONS = {"spring": "Весна", "summer": "Лето", "autumn": "Осень", "winter": "Зима"}
STEP = 100        # ширина одной распродажи
TOP = 44          # высота линии без скидки
DEPTH = 1.5       # на сколько точек опускается линия за 1% скидки
MAX_PAST = 4      # сколько прошлых распродаж показываем


def dip(x: float, discount: int) -> str:
    """Плавный спуск к скидке и подъём обратно: две кривые Безье."""
    bottom = TOP + discount * DEPTH
    middle, end = x + STEP / 2, x + STEP
    return (f"C{x + 28},{TOP} {middle - 24},{bottom} {middle},{bottom} "
            f"C{middle + 24},{bottom} {end - 28},{TOP} {end},{TOP} ")


def labels(x: float, sale: Sale, discount: int, note: str = "", css: str = "") -> str:
    """Подписи одной распродажи: скидка под линией и сезон внизу."""
    middle = x + STEP / 2
    y = TOP + discount * DEPTH + 22
    value = f"−{discount}%" if discount else "0%"
    text = f'<text class="value {css}" x="{middle}" y="{y}">{value}</text>'
    if note:
        text += f'<text class="note {css}" x="{middle}" y="{y + 18}">{note}</text>'
    return text + (f'<text class="season" x="{middle}" y="238">'
                   f'{SEASONS[sale.season]} {sale.start.year}</text>')


def price_line(report: Report) -> str:
    """Собирает SVG: сплошная линия — что было, пунктир — прогноз."""
    past = report.results[-MAX_PAST:]
    best = report.best_wait
    now = len(past) * STEP
    width = (len(past) + len(report.forecasts)) * STEP
    marks = ""

    solid = f"M0,{TOP} "
    for number, result in enumerate(past):
        solid += dip(number * STEP, result.discount)
        marks += labels(number * STEP, result.sale, result.discount)

    dashed = f"M{now},{TOP} "
    highlight = ""
    for number, item in enumerate(report.forecasts, start=len(past)):
        x = number * STEP
        dashed += dip(x, item.discount)
        css = "best" if item is best else "future"
        marks += labels(x, item.sale, item.discount,
                        money(item.price, report.game.currency), css)
        if item is best:
            highlight = f'<path class="line best" d="M{x},{TOP} {dip(x, item.discount)}"/>'

    # Во время распродажи точка «сейчас» стоит внутри неё, иначе — перед прогнозом.
    dot_x, dot_y = now, TOP
    if report.current_sale and past and past[-1].sale is report.current_sale:
        dot_x, dot_y = now - STEP / 2, TOP + report.game.discount * DEPTH
    return (f'<div class="chart"><svg viewBox="-24 0 {width + 48} 250" role="img" '
            f'aria-label="Скидки на прошлых распродажах и прогноз">'
            f'<path class="line past" d="{solid}"/><path class="line future" d="{dashed}"/>'
            f'{highlight}<circle cx="{dot_x}" cy="{dot_y}" r="5"/>'
            f'<text class="now" x="{dot_x}" y="{TOP - 18}">сейчас</text>{marks}</svg></div>')
