"""Apex — локальный учёт результатов картингового центра."""

import os
import re
import secrets
from math import ceil
from pathlib import Path

import psycopg
from babel.core import Locale
from dotenv import load_dotenv
from flask import (
    Flask, abort, flash, redirect, render_template, request, session, url_for,
)
from psycopg.rows import dict_row

from forms import (
    DELETE_ERRORS, LABELS, MAX_INT, REFERENCES, choices, database_error,
    date_time, initial_values, row_label, seconds, validate,
)
from queries import HISTORY, PROTOCOL, RECORDS, USAGE
from tables import TABLES, get_rows, row_key

load_dotenv(Path(__file__).with_name(".env"), interpolate=False)
app = Flask(__name__)
app.config.update(SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_NAME="apex_session", MAX_CONTENT_LENGTH=1024 * 1024)
app.jinja_env.filters.update(seconds=seconds, date_time=date_time)
app.jinja_env.globals.update(tables=TABLES, label=row_label, row_key=row_key,
                             plural=Locale("ru").plural_form)
PAGE_SIZE = 20


def connect():
    return psycopg.connect(os.getenv("APEX_DATABASE_URL", "dbname=apex"),
                           row_factory=dict_row, connect_timeout=4)


@app.before_request
def protect_forms():
    if request.method == "POST":
        if not session.get("token") or request.form.get("token") != session["token"]:
            abort(400)
    elif request.endpoint in ("edit", "delete") and "token" not in session:
        session["token"] = secrets.token_urlsafe(24)


def number(name):
    value = request.args.get(name, type=int)
    return value if value and 0 < value <= MAX_INT else None


def filters(section):
    result = {}
    if section in ("heats", "results") and number("track"):
        result["track"] = number("track")
    if section == "results" and number("heat"):
        result["heat"] = number("heat")
    if section in ("drivers", "results") and request.args.get("q", "").strip():
        result["q"] = request.args["q"].strip()
    return result


def back_url(section):
    if section == "results" and request.args.get("source") == "home":
        return url_for("home", heat=number("heat"))
    return url_for("listing", section=section, page=number("page"), **filters(section))


def get_table(section):
    if section not in TABLES:
        abort(404)
    return TABLES[section]


def parse_key(section, key):
    parts = key.split("-")
    if len(parts) != (2 if section == "results" else 1):
        abort(404)
    if any(not re.fullmatch("[0-9]{1,10}", x) or not 0 < int(x) <= MAX_INT for x in parts):
        abort(404)
    return tuple(map(int, parts))


@app.get("/")
def home():
    with connect() as db:
        heats = get_rows(db, "heats")
        heat_id = number("heat")
        selected = next((h for h in heats if h["id"] == heat_id), None)
        if heat_id and not selected:
            flash("Этот заезд больше недоступен. Откройте другой протокол.")
        if not selected and heats:
            selected = heats[0]
        recent = heats[:5]
        results, records = [], []
        if selected:
            if selected not in recent:
                recent = [selected, *recent[:4]]
            results = db.execute(PROTOCOL, (selected["id"],)).fetchall()
            records = [r for r in db.execute(RECORDS)
                       if r["track_id"] == selected["track_id"] and r["ms"] is not None]
    return render_template("home.html", title="Протоколы заездов", section="home",
                           recent=recent, heat=selected, rows=results, records=records)


@app.get("/<section>")
def listing(section):
    table = get_table(section)
    active = filters(section)
    with connect() as db:
        rows = get_rows(db, section, **active)
        tracks = get_rows(db, "tracks") if section in ("heats", "results") else []
        heats = get_rows(db, "heats") if section == "results" else []
    pages = max(1, ceil(len(rows) / PAGE_SIZE))
    page = min(number("page") or 1, pages)
    start = (page - 1) * PAGE_SIZE
    state = dict(active, page=page) if page > 1 else active
    return render_template("list.html", section=section, title=table.title, table=table,
                           rows=rows[start:start + PAGE_SIZE], total=len(rows), tracks=tracks,
                           heats=heats, page=page, pages=pages, filters=active, state=state)


@app.route("/<section>/new", defaults={"key": None}, methods=["GET", "POST"])
@app.route("/<section>/<key>/edit", methods=["GET", "POST"])
def edit(section, key):
    table = get_table(section)
    old_key = parse_key(section, key) if key else ()
    errors = {}
    with connect() as db:
        if key:
            record = db.execute(table.select, old_key).fetchone()
            if not record:
                abort(404)
            values = initial_values(record)
        else:
            values = {}
            if section == "results" and number("heat"):
                values["heat_id"] = str(number("heat"))
            if section == "heats" and number("track"):
                values["track_id"] = str(number("track"))

        if request.method == "POST":
            values = {f: request.form.get(f, "") for f in table.fields}
            params, errors = validate(table.fields, values)
            if not errors:
                try:
                    # Последние параметры UPDATE — прежний ключ, даже при его изменении.
                    sql = table.update if key else table.insert
                    if db.execute(sql, (*params, *old_key)).rowcount != 1:
                        abort(404)
                    db.commit()
                except psycopg.IntegrityError as exc:
                    db.rollback()
                    field, message = database_error(exc.diag.constraint_name, section, values)
                    errors[field] = message
                except psycopg.errors.ProgramLimitExceeded:
                    # Слишком длинное название может не поместиться в уникальный индекс.
                    db.rollback()
                    field = max(values, key=lambda name: len(values[name].encode("utf-8")))
                    errors[field] = "Слишком длинный текст. Сократите его и сохраните ещё раз."
                except psycopg.DataError:
                    db.rollback()
                    errors[table.fields[0]] = "Проверьте формат и длину введённых данных."
                else:
                    flash("Изменения сохранены." if key else "Запись добавлена.")
                    return redirect(back_url(section), code=303)

        options = choices(db, section)
    title = ("Изменить " if key else "Добавить ") + table.item
    return render_template("form.html", section=section, title=title, table=table,
                           values=values, options=options, labels=LABELS, errors=errors,
                           references=REFERENCES, back=back_url(section))


@app.route("/<section>/<key>/delete", methods=["GET", "POST"])
def delete(section, key):
    table = get_table(section)
    old_key = parse_key(section, key)
    error = None
    with connect() as db:
        row = next((r for r in get_rows(db, section) if str(row_key(section, r)) == key), None)
        if not row:
            abort(404)
        if request.method == "POST":
            try:
                if db.execute(table.delete, old_key).rowcount != 1:
                    abort(404)
                db.commit()
            except psycopg.IntegrityError as exc:
                db.rollback()
                error = DELETE_ERRORS.get(exc.diag.constraint_name, "Проверьте связанные записи.")
            else:
                flash("Запись удалена.")
                return redirect(back_url(section), code=303)
    return render_template("delete.html", section=section, title="Удаление записи",
                           item=table.item, name=row_label(section, row),
                           back=back_url(section), error=error)


@app.get("/stats")
def stats():
    view = request.args.get("view", "records")
    drivers, driver_id = [], None
    with connect() as db:
        if view == "records":
            rows = db.execute(RECORDS).fetchall()
        elif view == "usage":
            rows = db.execute(USAGE).fetchall()
        elif view == "history":
            drivers = get_rows(db, "drivers")
            driver_id = number("driver")
            if drivers and driver_id not in {d["id"] for d in drivers}:
                driver_id = min(d["id"] for d in drivers)
            rows = db.execute(HISTORY, (driver_id,)).fetchall() if driver_id else []
        else:
            abort(404)
    return render_template("stats.html", title="Статистика", section="stats", view=view,
                           rows=rows, drivers=drivers, driver_id=driver_id)


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(413)
def request_error(exc):
    messages = {
        400: "Обновите страницу и откройте форму заново.",
        404: "Запись или страница недоступна. Выберите раздел в меню.",
        405: "Откройте форму из списка записей.",
        413: "Слишком большой объём данных. Сократите текст в форме.",
    }
    return render_template("error.html", title="Не удалось открыть страницу",
                           message=messages[exc.code]), exc.code


@app.errorhandler(psycopg.Error)
def database_unavailable(exc):
    return render_template("error.html", title="База данных недоступна",
                           message="Проверьте запуск PostgreSQL, настройки подключения и наличие таблиц."), 503


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5054, debug=False)
