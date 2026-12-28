"""Интерфейс в браузере. Запуск: streamlit run app.py"""

import os
from html import escape
from pathlib import Path

import streamlit as st

from tracker.chart import SEASONS, price_line
from tracker.errors import TrackerError
from tracker.forecast import Report, money
from tracker.history import LocalHistory
from tracker.service import check_game, demo_report
from tracker.settings import load_key, save_key
from tracker.steam import SteamStore

MAX_CHOICES = 6
STYLE_FILE = Path(__file__).parent / "static" / "style.css"


def show_answer(report: Report) -> None:
    """Главное на странице: короткий ответ, цены и объяснение."""
    game = report.game
    # escape не даёт названию игры сломать разметку страницы.
    image = f'<img src="{escape(game.image)}" alt="">' if game.image else ""
    prices = ""
    if not game.is_free:
        prices = f"Сейчас {money(game.price, game.currency)}"
        if game.discount:
            prices += f" <s>{money(game.regular, game.currency)}</s>"
        if report.best_wait:
            prices += f", будет около <b>{money(report.best_wait.price, game.currency)}</b>"
        prices = f'<p class="prices">{prices}</p>'
    st.html(f'<div class="answer"><div><p class="game">{escape(game.name)}</p>'
            f"<h1>{report.headline()}</h1></div>{image}</div>"
            f'{prices}<p class="why">{escape(report.advice())}</p>')


def show_details(report: Report) -> None:
    """Линия цены и таблица со всеми распродажами."""
    if len(report.results) > 1:
        st.markdown(price_line(report), unsafe_allow_html=True)  # st.html вырезает SVG
    if report.forecasts:
        nearest = report.best_wait or report.forecasts[0]
        known = f"{nearest.high}%" if nearest.low == nearest.high else (
            f"от {nearest.low} до {nearest.high}%")
        st.caption(f"Надёжность прогноза {nearest.confidence}: "
                   f"на последних распродажах скидка была {known}.")
    if report.current_sale:
        st.caption(f"Сейчас идёт распродажа «{report.current_sale.title}», "
                   f"до {report.current_sale.end:%d.%m.%Y}.")
    if not report.results:
        return

    with st.expander("Все распродажи"):
        rows = [{"Распродажа": item.sale.title + (" (дата примерная)" if item.sale.is_estimate else ""),
                 "Начало": f"{item.sale.start:%d.%m.%Y}",
                 "Скидка": f"≈ {item.discount}%",
                 "Цена": f"≈ {money(item.price, report.game.currency)}"}
                for item in reversed(report.forecasts)]
        rows += [{"Распродажа": result.sale.title,
                  "Начало": f"{result.sale.start:%d.%m.%Y}",
                  "Скидка": f"{result.discount}%" if result.record else "не было",
                  "Цена": money(result.record.price, result.record.currency) if result.record else ""}
                 for result in reversed(report.results)]
        st.table(rows, border="horizontal", hide_index=True)
        st.caption(f"≈ прогноз. История цен: {report.source}.")


def show_report(report: Report) -> None:
    """Показывает весь ответ по одной игре."""
    show_answer(report)
    if not report.game.is_free:
        show_details(report)


def ask_past_sales(report: Report) -> None:
    """Форма для скидок прошлых распродаж: прогноз без ключа IsThereAnyDeal."""
    known = {result.sale: result.discount for result in report.results}
    with st.expander("Дополнить прошлые скидки", expanded=not report.forecasts):
        st.markdown("Необязательно, но с ними прогноз надёжнее. Впишите скидку в процентах, "
                    "0 — если её не было. Историю цен показывает "
                    f"[SteamDB](https://steamdb.info/app/{report.game.appid}/).")
        with st.form(f"past-{report.game.appid}", border=False):
            values = []
            for column, sale in zip(st.columns(len(report.past_sales)), report.past_sales):
                values.append(column.number_input(
                    f"{SEASONS[sale.season]} {sale.start.year}", 0, 100, known.get(sale),
                    placeholder="%", help=f"{sale.start:%d.%m.%Y} – {sale.end:%d.%m.%Y}"))
            if st.form_submit_button("Сохранить и посчитать"):
                entered = [(sale, value) for sale, value in zip(report.past_sales, values)
                           if value is not None]
                LocalHistory().save_past(report.game, entered)
                st.rerun()


def ask_key() -> str:
    """Поле для ключа истории цен. Сохраняет ключ, только если отмечена галочка."""
    saved = load_key()
    if "api_key" not in st.session_state:
        st.session_state.api_key = os.environ.get("ITAD_API_KEY") or saved
        st.session_state.remember = bool(saved)
    api_key = st.text_input("Ключ IsThereAnyDeal", key="api_key", type="password",
                            help="Необязательно. С ключом прошлые скидки загружаются сами.").strip()
    remember = st.checkbox("Запомнить ключ на этом компьютере", key="remember")
    wanted = api_key if remember else ""
    if wanted != saved:
        try:
            save_key(wanted)
        except TrackerError as error:
            st.warning(str(error))
    return api_key


def main() -> None:
    """Собирает страницу: поиск, ответ, настройки."""
    st.set_page_config(page_title="Steam Price Tracker", page_icon="🎮")
    st.html(STYLE_FILE)

    page = st.container()  # ответ выше настроек, хотя настройки читаются первыми
    with st.expander("Настройки"):
        max_wait = st.slider("Сколько дней готов ждать", 0, 365, 90)
        country = st.text_input("Страна магазина", "ru", max_chars=2)
        api_key = ask_key()

    with page:
        text = st.text_input("Купить сейчас или подождать распродажу?",
                             placeholder="Название игры или ссылка")
        try:
            if not text:
                if st.toggle("Показать учебный пример"):
                    show_report(demo_report(max_wait))
                return
            store = SteamStore(country)
            found = store.search(text)[:MAX_CHOICES]
            number = 0
            if len(found) > 1:
                number = st.pills("Какая игра?", range(len(found)), default=0, required=True,
                                  key=f"games-{text}", label_visibility="collapsed",
                                  format_func=lambda index: found[index][1])
            report, warnings = check_game(found[number][0], store, api_key, max_wait)
            show_report(report)
            for warning in warnings:
                st.warning(warning)
            if not api_key and not report.game.is_free:
                ask_past_sales(report)
        except TrackerError as error:
            st.error(str(error))


main()
