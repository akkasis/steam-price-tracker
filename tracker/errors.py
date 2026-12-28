"""Ошибки программы. Все они наследуются от TrackerError."""


class TrackerError(Exception):
    """Ожидаемая ошибка, текст которой можно показать пользователю."""


class InputError(TrackerError):
    """Пользователь ввёл что-то некорректное."""


class NotFoundError(TrackerError):
    """Игра или её цена не найдены."""


class LoadError(TrackerError):
    """Не удалось загрузить или прочитать данные."""
