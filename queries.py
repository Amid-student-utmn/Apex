"""Четыре запроса к протоколам. Времена и отставания остаются в мс."""

PROTOCOL = """
    SELECT h.id AS heat_id, h.started_at, t.name AS track_name, t.length_m,
           d.id AS driver_id, d.full_name, k.kart_no, m.manufacturer, m.model_name,
           r.laps, r.best_lap_ms,
           RANK() OVER (ORDER BY r.best_lap_ms) AS place,
           r.best_lap_ms - MIN(r.best_lap_ms) OVER () AS gap_ms
    FROM results r
    JOIN heats h ON h.id = r.heat_id
    JOIN tracks t ON t.id = h.track_id
    JOIN drivers d ON d.id = r.driver_id
    JOIN karts k ON k.kart_no = r.kart_no
    JOIN kart_models m ON m.id = k.model_id
    WHERE h.id = %s
    ORDER BY r.best_lap_ms, d.id
"""

# Возвращаем все равные рекорды. Для новой трассы время пока NULL.
RECORDS = """
    WITH times AS (
        SELECT h.track_id, r.heat_id, r.driver_id, r.best_lap_ms
        FROM heats h JOIN results r ON r.heat_id = h.id
    ), best AS (
        SELECT track_id, MIN(best_lap_ms) AS ms
        FROM times GROUP BY track_id
    )
    SELECT t.id AS track_id, t.name, t.length_m, b.ms,
           x.heat_id, x.driver_id, d.full_name
    FROM tracks t
    LEFT JOIN best b ON b.track_id = t.id
    LEFT JOIN times x ON x.track_id = t.id AND x.best_lap_ms = b.ms
    LEFT JOIN drivers d ON d.id = x.driver_id
    ORDER BY t.id, x.heat_id, x.driver_id
"""

HISTORY = """
    SELECT r.heat_id, h.started_at, t.name AS track_name, r.kart_no,
           m.manufacturer, m.model_name, r.laps, r.best_lap_ms
    FROM results r
    JOIN heats h ON h.id = r.heat_id
    JOIN tracks t ON t.id = h.track_id
    JOIN karts k ON k.kart_no = r.kart_no
    JOIN kart_models m ON m.id = k.model_id
    WHERE r.driver_id = %s
    ORDER BY h.started_at DESC, h.id DESC
"""

USAGE = """
    SELECT k.kart_no, m.manufacturer, m.model_name,
           COUNT(r.heat_id) AS starts
    FROM karts k
    JOIN kart_models m ON m.id = k.model_id
    LEFT JOIN results r ON r.kart_no = k.kart_no
    GROUP BY k.kart_no, m.manufacturer, m.model_name
    ORDER BY starts DESC, k.kart_no
"""
