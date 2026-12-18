"""Списки и операции над шестью таблицами. Все значения передаются отдельно."""

from typing import NamedTuple


class Table(NamedTuple):
    title: str
    item: str                 # название записи в винительном падеже
    fields: tuple[str, ...]   # порядок полей формы и параметров SQL
    select: str
    insert: str
    update: str
    delete: str


TABLES = {
    "heats": Table(
        "Заезды", "заезд", ("track_id", "started_at"),
        "SELECT * FROM heats WHERE id = %s",
        "INSERT INTO heats (track_id, started_at) VALUES (%s, %s)",
        "UPDATE heats SET track_id = %s, started_at = %s WHERE id = %s",
        "DELETE FROM heats WHERE id = %s",
    ),
    "results": Table(
        "Результаты", "результат", ("heat_id", "driver_id", "kart_no", "laps", "best_lap_ms"),
        "SELECT * FROM results WHERE heat_id = %s AND driver_id = %s",
        """INSERT INTO results (heat_id, driver_id, kart_no, laps, best_lap_ms)
           VALUES (%s, %s, %s, %s, %s)""",
        """UPDATE results SET heat_id = %s, driver_id = %s, kart_no = %s,
                  laps = %s, best_lap_ms = %s
           WHERE heat_id = %s AND driver_id = %s""",
        "DELETE FROM results WHERE heat_id = %s AND driver_id = %s",
    ),
    "drivers": Table(
        "Пилоты", "пилота", ("full_name",),
        "SELECT * FROM drivers WHERE id = %s",
        "INSERT INTO drivers (full_name) VALUES (%s)",
        "UPDATE drivers SET full_name = %s WHERE id = %s",
        "DELETE FROM drivers WHERE id = %s",
    ),
    "tracks": Table(
        "Трассы", "трассу", ("name", "length_m"),
        "SELECT * FROM tracks WHERE id = %s",
        "INSERT INTO tracks (name, length_m) VALUES (%s, %s)",
        "UPDATE tracks SET name = %s, length_m = %s WHERE id = %s",
        "DELETE FROM tracks WHERE id = %s",
    ),
    "karts": Table(
        "Карты", "карт", ("kart_no", "model_id"),
        "SELECT * FROM karts WHERE kart_no = %s",
        "INSERT INTO karts (kart_no, model_id) VALUES (%s, %s)",
        "UPDATE karts SET kart_no = %s, model_id = %s WHERE kart_no = %s",
        "DELETE FROM karts WHERE kart_no = %s",
    ),
    "kart_models": Table(
        "Модели картов", "модель", ("manufacturer", "model_name"),
        "SELECT * FROM kart_models WHERE id = %s",
        "INSERT INTO kart_models (manufacturer, model_name) VALUES (%s, %s)",
        "UPDATE kart_models SET manufacturer = %s, model_name = %s WHERE id = %s",
        "DELETE FROM kart_models WHERE id = %s",
    ),
}

LISTS = {
    "heats": """
        SELECT h.id, h.track_id, h.started_at, t.name AS track_name, t.length_m,
               COUNT(r.driver_id) AS participants
        FROM heats h JOIN tracks t ON t.id = h.track_id
        LEFT JOIN results r ON r.heat_id = h.id
        WHERE (%(track)s::integer IS NULL OR h.track_id = %(track)s)
        GROUP BY h.id, t.id
        ORDER BY h.started_at DESC, h.id DESC
    """,
    "results": """
        SELECT r.*, h.started_at, t.name AS track_name, d.full_name,
               m.manufacturer, m.model_name
        FROM results r
        JOIN heats h ON h.id = r.heat_id
        JOIN tracks t ON t.id = h.track_id
        JOIN drivers d ON d.id = r.driver_id
        JOIN karts k ON k.kart_no = r.kart_no
        JOIN kart_models m ON m.id = k.model_id
        WHERE (%(track)s::integer IS NULL OR h.track_id = %(track)s)
          AND (%(heat)s::integer IS NULL OR h.id = %(heat)s)
          AND POSITION(LOWER(%(q)s) IN LOWER(d.full_name)) > 0
        ORDER BY h.started_at DESC, h.id DESC, r.best_lap_ms, r.driver_id
    """,
    "drivers": """
        SELECT * FROM drivers
        WHERE POSITION(LOWER(%(q)s) IN LOWER(full_name)) > 0
        ORDER BY full_name, id
    """,
    "tracks": "SELECT * FROM tracks ORDER BY id",
    "karts": """
        SELECT k.kart_no, m.manufacturer, m.model_name
        FROM karts k JOIN kart_models m ON m.id = k.model_id
        ORDER BY k.kart_no
    """,
    "kart_models": "SELECT * FROM kart_models ORDER BY manufacturer, model_name",
}


def get_rows(db, section, track=None, heat=None, q=""):
    return db.execute(LISTS[section], {"track": track, "heat": heat, "q": q}).fetchall()


def row_key(section, row):
    if section == "results":
        return f"{row['heat_id']}-{row['driver_id']}"
    return row["kart_no"] if section == "karts" else row["id"]
