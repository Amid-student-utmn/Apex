"""Русские подписи, ввод и сообщения об ограничениях PostgreSQL."""

import re
from datetime import datetime
from decimal import Decimal

from babel.dates import format_datetime
from babel.numbers import format_decimal

from tables import TABLES, get_rows

MAX_INT = 2_147_483_647

LABELS = {
    "full_name": "ФИО пилота",
    "name": "Название трассы",
    "length_m": "Длина, м",
    "manufacturer": "Производитель",
    "model_name": "Название модели",
    "kart_no": "Номер карта",
    "model_id": "Модель карта",
    "track_id": "Трасса",
    "started_at": "Дата и время старта",
    "heat_id": "Заезд",
    "driver_id": "Пилот",
    "laps": "Количество кругов",
    "best_lap_ms": "Лучшее время круга, с",
}

# Имена внешних ключей в форме → разделы со связанными записями.
REFERENCES = {
    "model_id": "kart_models", "track_id": "tracks", "heat_id": "heats",
    "driver_id": "drivers", "kart_no": "karts",
}


def seconds(ms):
    return format_decimal(Decimal(ms) / 1000, "0.000", locale="ru")


def date_time(value, style="short"):
    date = {"short": "dd.MM.yyyy", "long": "d MMMM yyyy", "compact": "dd.MM"}[style]
    clock = "HH:mm:ss" if value.second else "HH:mm"
    separator = " " if style == "short" else " · "
    return format_datetime(value, date + separator + clock, locale="ru")


def row_label(section, row):
    if section == "heats":
        return f"Заезд № {row['id']} · {row['track_name']} · {date_time(row['started_at'])}"
    if section == "drivers":
        return f"{row['full_name']} · № {row['id']}"
    if section == "tracks":
        return f"{row['name']} · {row['length_m']} м"
    if section == "results":
        return f"Заезд № {row['heat_id']} · {row['full_name']} · № {row['driver_id']}"
    model = f"{row['manufacturer']} {row['model_name']}"
    return f"№ {row['kart_no']} · {model}" if section == "karts" else model


def choices(db, section):
    """У карта kart_no вводится вручную, у результата выбирается из списка."""
    options = {}
    for field in TABLES[section].fields:
        if field not in REFERENCES or (section == "karts" and field == "kart_no"):
            continue
        target = REFERENCES[field]
        key = "kart_no" if target == "karts" else "id"
        options[field] = [(str(r[key]), row_label(target, r)) for r in get_rows(db, target)]
    return options


def initial_values(record):
    values = {key: str(value) for key, value in record.items()}
    if "best_lap_ms" in record:
        values["best_lap_ms"] = seconds(record["best_lap_ms"])
    if "started_at" in record:
        values["started_at"] = record["started_at"].isoformat(timespec="seconds")
    return values


def milliseconds(value):
    # Через Decimal, чтобы, например, 42,318 всегда давало ровно 42 318 мс.
    if not re.fullmatch(r"[0-9]{1,7}([.,][0-9]{1,3})?", value):
        raise ValueError("Укажите секунды с точностью до тысячных, например 42,318 или 42.318.")
    ms = int(Decimal(value.replace(",", ".")) * 1000)
    if not 1 <= ms <= MAX_INT:
        raise ValueError("Введите время от 0,001 до 2 147 483,647 с.")
    return ms


def parse_field(field, value):
    value = value.strip()
    if not value or "\x00" in value:
        raise ValueError("Заполните поле. Одних пробелов недостаточно.")
    if field == "best_lap_ms":
        return milliseconds(value)
    if field == "started_at":
        try:
            start = datetime.fromisoformat(value)
            # Браузер передаёт местное время с минутами или целыми секундами.
            formats = (start.isoformat(timespec="minutes"), start.isoformat(timespec="seconds"))
            if start.tzinfo or value not in formats:
                raise ValueError
            return start
        except ValueError:
            raise ValueError("Укажите местные дату и время с точностью до секунды.") from None
    if field in REFERENCES or field in ("length_m", "laps"):
        if not re.fullmatch(r"[0-9]{1,10}", value) or not 1 <= int(value) <= MAX_INT:
            raise ValueError("Введите целое число от 1 до 2 147 483 647.")
        return int(value)
    return value


def validate(fields, values):
    parsed, errors = [], {}
    for field in fields:
        try:
            parsed.append(parse_field(field, values.get(field, "")))
        except ValueError as error:
            errors[field] = str(error)
    return parsed, errors


def database_error(constraint, section, values):
    if constraint == "results_kart_fk" and section == "karts":
        return "kart_no", "Карт уже использован в заезде. Оставьте его прежний номер."
    errors = {
        "tracks_name_unique": ("name", "Трасса с таким названием уже есть. Выберите другое название."),
        "kart_models_pair_unique": ("model_name", "Эта модель производителя уже есть. Проверьте название."),
        "karts_pk": ("kart_no", "Этот номер занят. Укажите другой инвентарный номер."),
        "heats_start_unique": ("started_at", "На этой трассе уже есть старт в это время. Измените время или трассу."),
        "results_pk": ("driver_id", "У пилота уже есть результат в этом заезде. Выберите другого пилота или исправьте его результат."),
        "results_kart_unique": ("kart_no", f"Карт № {values.get('kart_no')} уже занят в этом заезде. Выберите другой карт."),
        "karts_model_fk": ("model_id", "Модель больше недоступна. Выберите другую модель."),
        "heats_track_fk": ("track_id", "Трасса больше недоступна. Выберите другую трассу."),
        "results_heat_fk": ("heat_id", "Заезд больше недоступен. Выберите другой заезд."),
        "results_driver_fk": ("driver_id", "Пилот больше недоступен. Выберите другого пилота."),
        "results_kart_fk": ("kart_no", "Карт больше недоступен. Выберите другой карт."),
    }
    return errors.get(constraint, (next(iter(values)), "Проверьте данные и повторите сохранение."))


DELETE_ERRORS = {
    "heats_track_fk": "На трассе есть заезды. Сначала проверьте их в разделе «Заезды».",
    "karts_model_fk": "Модель назначена картам. Проверьте их в разделе «Карты».",
    "results_kart_fk": "Карт уже использован в заезде. Удалить его нельзя, пока есть связанные результаты.",
    "results_driver_fk": "У пилота есть результаты. Сначала проверьте его историю в статистике.",
    "results_heat_fk": "В заезде есть результаты. Сначала проверьте протокол.",
}
