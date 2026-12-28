"""Интерфейс в браузере. Запуск: streamlit run app.py"""

import os

import streamlit as st

from tracker.errors import TrackerError
from tracker.forecast import Report, money
from tracker.service import check_game, demo_report
from tracker.steam import SteamStore


def show_report(report: Report) -> None:
    """Рисует отчёт: цену, совет, прогноз и прошлые распродажи."""
    game = report.game
    st.header(game.name)
    st.caption(f"Данные на {report.today:%d.%m.%Y}")
    if game.is_free:
        st.success(report.advice())
        return

    now, following, saving = st.columns(3)
    now.metric("Цена сейчас", money(game.price, game.currency),
               f"-{game.discount}%" if game.discount else None, delta_color="inverse")
    days_left = (report.next_sale.start - report.today).days
    following.metric("До распродажи", f"{days_left} дн.", report.next_sale.title,
                     delta_color="off", delta_arrow="off")
    best = report.best_wait
    saving.metric("Экономия, если ждать", money(best.saving, game.currency) if best else "—")

    if best:
        st.info(report.advice())
    else:
        st.success(report.advice())
    if report.current_sale:
        st.caption(f"Сейчас идёт распродажа «{report.current_sale.title}», "
                   f"до {report.current_sale.end:%d.%m.%Y}")

    if report.forecasts:
        st.subheader("Прогноз")
        st.dataframe([{
            "Распродажа": item.sale.title,
            "Начало": f"{item.sale.start:%d.%m.%Y}" + (" ≈" if item.sale.is_estimate else ""),
            "Ждать, дней": item.days_left,
            "Скидка": f"{item.discount}%",
            "За год было": f"{item.low}–{item.high}%",
            "Цена": money(item.price, game.currency),
            "Надёжность": item.confidence,
        } for item in report.forecasts], hide_index=True)
        if any(item.sale.is_estimate for item in report.forecasts):
            st.caption("≈ Valve ещё не объявила дату, она рассчитана по прошлому году.")

    if report.results:
        st.subheader("Прошлые распродажи")
        st.bar_chart([{"Распродажа": f"{result.sale.start:%Y-%m}", "Скидка, %": result.discount}
                      for result in report.results], x="Распродажа", y="Скидка, %")
        st.dataframe([{
            "Распродажа": result.sale.title,
            "Скидка": f"{result.discount}%" if result.record else "не было",
            "Цена": money(result.record.price, result.record.currency) if result.record else "—",
        } for result in reversed(report.results)], hide_index=True)
        st.caption(f"Источник истории: {report.source}")


def main() -> None:
    """Собирает страницу: поиск, настройки, отчёт."""
    st.set_page_config(page_title="Steam Price Tracker", page_icon="🎮")
    st.title("Steam Price Tracker")
    st.write("Купить игру сейчас или подождать распродажу?")

    with st.sidebar:
        country = st.text_input("Страна магазина", "ru", max_chars=2)
        max_wait = st.slider("Готов ждать, дней", 0, 365, 90)
        api_key = st.text_input("Ключ IsThereAnyDeal", os.environ.get("ITAD_API_KEY", ""),
                                type="password", help="Нужен для истории цен. Не сохраняется.")
        demo = st.toggle("Учебный пример")

    try:
        if demo:
            show_report(demo_report(max_wait))
            return
        text = st.text_input("Название игры или ссылка на Steam", placeholder="Hades")
        if not text:
            return
        store = SteamStore(country)
        found = store.search(text)
        appid, _ = st.selectbox("Игра", found, format_func=lambda pair: pair[1])
        report, warnings = check_game(appid, store, api_key, max_wait)
        show_report(report)
        for warning in warnings:
            st.warning(warning)
        if not api_key and not report.game.is_free:
            st.caption("Без ключа программа знает только цены, которые видела сама.")
    except TrackerError as error:
        st.error(str(error))


main()
