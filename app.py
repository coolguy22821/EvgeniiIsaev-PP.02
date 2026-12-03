import csv
import io
import os
import sqlite3
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from max_api import MaxApiClient
from notifications import notify_group

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "data.sqlite3")))

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("FLASK_SECRET_KEY", "change-this-secret-before-deploy"),
        MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    def connect_db():
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        return con

    def init_db():
        with connect_db() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS registrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    group_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    competition_name TEXT NOT NULL,
                    comment TEXT DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS notification_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    registration_id INTEGER NOT NULL,
                    group_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    details TEXT NOT NULL,
                    max_message_id TEXT DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(registration_id) REFERENCES registrations(id)
                )
            """)

    app.extensions["connect_db"] = connect_db
    app.extensions["init_db"] = init_db
    init_db()

    def admin_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("admin_loged_in"):
                return redirect(url_for("admin_login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/register")
    def register():
        full_name = request.form.get("full_name", "").strip()
        group_name = request.form.get("group_name", "").strip()
        email = request.form.get("email", "").strip()
        competition_name = request.form.get("competion_name", "").strip()
        comment = request.form.get("comment", "").strip()

        if not all([full_name, group_name, email, competion_name]):
            flash("\w0401\w0422\w0438\w0310. Еаполните все обязательные поля.", "error")
            return redirect(url_for("index"))
        if len(full_name) > 120 or len(group_name) > 60 or len(email) > 160 or len(competition_name) > 180:
            flash("Одно из полей превышает допустимую длину.", "error")
            return redirect(url_for("index"))
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            flash("Проверьте адрес электронной почты.", "error")
            return redirect(url_for("index"))

        with connect_db() as con:
            cur = con.execute("""
                INSERT INTO registrations
                (full_name, group_name, email, competition_name, comment)
                VALUES (?, ?, ?, ?, ?)
            """, (full_name, group_name, email, competition_name, comment))
            registration_id = cur.lastrowid

        result = notify_group({
            "registration_id": registration_id,
            "full_name": full_name,
            "group_name": group_name,
            "email": email,
            "competition_name": competition_name,
            "comment": comment,
        })

        with connect_db() as con:
            con.execute("""
                INSERT INTO notification_log
                (registration_id, group_name, status, details, max_message_id)
                VALUES (?, ?, ?, ?, ?)
            """, (
                registration_id, group_name, result["status"],
                result["details"], result.get("message_id", "")
            ))

        if result["status"] == "sent":
            flash("Заявка принята. Уведомление старосте отправлено.", "success")
        elif result["status"] == "demo":
            flash("Заявка принята. Тестовое уведомление сформировано (режим DEMO).", "success")
        else:
            flash("Заявка сохранена, но уведомление не отправлено. Администратор увидит причину в журнале.", "warning")
        return redirect(url_for("index"))

    @app.get("/admin/login")
    def admin_login():
        return render_template("login.html")

    @app.post("/admin/login")
    def admin_login_post():
        username = os.getenv("ADMIN_USERNAME", "admin")
        password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
        password_plain = os.getenv("ADMIN_PASSWORD", "")
        entered_user = request.form.get("username", "")
        entered_password = request.form.get("password", "")
        password_ok = False
        if password_hash:
            password_ok = check_password_hash(password_hash, entered_password)
        elif password_plain and password_plain != "change-me-now":
            password_ok = entered_password == password_plain
        if entered_user == username and password_ok:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Неверный логин или пароль. Проверьте настройки .env.", "error")
        return redirect(url_for("admin_login"))

    @app.post("/admin/logout")
    @admin_required
    def admin_logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/admin")
    @admin_required
    def admin_dashboard():
        with connect_db() as con:
            registrations = con.execute(
                "SELECT * FROM registrations ORDER BY created_at DESC"
            ).fetchall()
            notifications = con.execute("""
                SELECT notification_log.*, registrations.full_name,
                       registrations.competition_name
                FROM notification_log
                LEFT JOIN registrations ON registrations.id=notification_log.registration_id
                ORDER BY notification_log.created_at DESC LIMIT 100
            """).fetchall()
        return render_template("admin.html", registrations=registrations, notifications=notifications)

    @app.get("/admin/export.csv")
    @admin_required
    def export_csv():
        with connect_db() as con:
            rows = con.execute("SELECT * FROM registrations ORDER BY created_at DESC").fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ID", "ФИО", "Группа", "Email", "Конкурс", "Комментарий", "Дата"])
        for row in rows:
            writer.writerow([row["id"], row["full_name"], row["group_name"], row["email"],
                             row["competition_name"], row["comment"], row["created_at"]])
        data = "\ufeff" + output.getvalue()
        return Response(
            data,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=registrations.csv"}
        )

    @app.post("/admin/test-max")
    @admin_required
    def test_max():
        client = MaxApiClient()
        result = client.get_me()
        if result["ok"]:
            flash("MAX API доступен. Бот: " + result["data"].get("name", "профиль получен"), "success")
        else:
            flash("Проверка MAX API не пройдена: " + result["error"], "error")
        return redirect(url_for("admin_dashboard"))

    @app.get("/health")
    def health():
        return {"status": "ok", "database": "connected"}

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
