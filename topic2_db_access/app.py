import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from dotenv import load_dotenv

load_dotenv()
from database import get_db, init_db, seed_demo_data
from rbac import has_permission, log_action

csrf = CSRFProtect()

def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("FLASK_SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.getenv("DATABASE_PATH", os.path.join(app.instance_path, "topic2.sqlite")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        WTF_CSRF_TIME_LIMIT=3600,
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)
    csrf.init_app(app)

    @app.before_request
    def load_user():
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            g.user = get_db().execute(
                "SELECT id, username, full_name, group_name FROM users WHERE id=?", (user_id,)
            ).fetchone()
            if g.user is None:
                session.clear()

    @app.context_processor
    def inject_helpers():
        if g.user is None:
            return {}
        db, uid = get_db(), g.user["id"]
        return {
            "can_create": has_permission(db, uid, "applications.create"),
            "can_update": has_permission(db, uid, "applications.update_status"),
            "can_manage": has_permission(db, uid, "users.manage"),
            "can_audit": has_permission(db, uid, "audit.read"),
            "can_view_access": has_permission(db, uid, "access.read"),
        }

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    def permission_required(code):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                if g.user is None:
                    return redirect(url_for("login", next=request.path))
                if not has_permission(get_db(), g.user["id"], code):
                    abort(403)
                return view(*args, **kwargs)
            return wrapped
        return decorator

    @app.route("/")
    def index():
        return redirect(url_for("dashboard")) if g.user else render_template("index.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            user = get_db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
                session.clear()
                session["user_id"] = user["id"]
                log_action(get_db(), user["id"], "login", "user", user["id"])
                get_db().commit()
                next_url = request.args.get("next", "")
                if next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(url_for("dashboard"))
            flash("Неверный логин или пароль.", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        db = get_db()
        log_action(db, g.user["id"], "logout", "user", g.user["id"])
        db.commit()
        session.clear()
        return redirect(url_for("index"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        db, uid = get_db(), g.user["id"]
        if has_permission(db, uid, "applications.read_all"):
            applications = db.execute("""
                SELECT a.*, u.full_name, u.group_name
                FROM applications a JOIN users u ON u.id=a.student_id
                ORDER BY a.created_at DESC
            """).fetchall()
        elif has_permission(db, uid, "applications.read_group"):
            applications = db.execute("""
                SELECT a.*, u.full_name, u.group_name
                FROM applications a JOIN users u ON u.id=a.student_id
                WHERE u.group_name=? ORDER BY a.created_at DESC
            """, (g.user["group_name"],)).fetchall()
        else:
            applications = db.execute("""
                SELECT a.*, u.full_name, u.group_name
                FROM applications a JOIN users u ON u.id=a.student_id
                WHERE a.student_id=? ORDER BY a.created_at DESC
            """, (uid,)).fetchall()
        roles = db.execute("""
            SELECT r.name, r.description FROM roles r
            JOIN user_roles ur ON ur.role_id=r.id WHERE ur.user_id=?
        """, (uid,)).fetchall()
        return render_template("dashboard.html", applications=applications, roles=roles)

    @app.route("/applications/new", methods=["GET", "POST"])
    @login_required
    @permission_required("applications.create")
    def new_application():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            if not title:
                flash("Укажите название проекта.", "error")
            elif len(title) > 160 or len(description) > 5000:
                flash("Превышена допустимая длина поля.", "error")
            else:
                db = get_db()
                cur = db.execute(
                    "INSERT INTO applications(student_id,title,description) VALUES(?,?,?)",
                    (g.user["id"], title, description)
                )
                log_action(db, g.user["id"], "create", "application", cur.lastrowid, "Создана заявка")
                db.commit()
                flash("Заявка создана.", "success")
                return redirect(url_for("dashboard"))
        return render_template("new_application.html")

    @app.post("/applications/<int:application_id>/status")
    @login_required
    @permission_required("applications.update_status")
    def update_status(application_id):
        status = request.form.get("status", "")
        if status not in {"На рассмотрении", "Одобрена", "Отклонена"}:
            abort(400)
        db = get_db()
        row = db.execute("SELECT id FROM applications WHERE id=?", (application_id,)).fetchone()
        if row is None:
            abort(404)
        db.execute("UPDATE applications SET status=? WHERE id=?", (status, application_id))
        log_action(db, g.user["id"], "update_status", "application", application_id, status)
        db.commit()
        flash("Статус заявки обновлён.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/admin/users", methods=["GET", "POST"])
    @login_required
    @permission_required("users.manage")
    def users():
        db = get_db()
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            full_name = request.form.get("full_name", "").strip()
            password = request.form.get("password", "")
            group_name = request.form.get("group_name", "").strip() or None
            role_name = request.form.get("role", "")
            role = db.execute("SELECT id FROM roles WHERE name=?", (role_name,)).fetchone()
            if not username or len(username) > 60 or not full_name or len(full_name) > 160:
                flash("Проверьте логин и ФИО.", "error")
            elif len(password) < 10:
                flash("Пароль должен содержать не менее 10 символов.", "error")
            elif role is None:
                flash("Выбрана неизвестная роль.", "error")
            else:
                try:
                    cur = db.execute(
                        "INSERT INTO users(username,password_hash,full_name,group_name) VALUES(?,?,?,?)",
                        (username, generate_password_hash(password), full_name, group_name)
                    )
                    db.execute("INSERT INTO user_roles(user_id,role_id) VALUES(?,?)", (cur.lastrowid, role["id"]))
                    log_action(db, g.user["id"], "create_user", "user", cur.lastrowid, f"Назначена роль {role_name}")
                    db.commit()
                    flash("Пользователь создан.", "success")
                    return redirect(url_for("users"))
                except Exception:
                    db.rollback()
                    flash("Не удалось создать пользователя: логин может быть занят.", "error")
        rows = db.execute("""
            SELECT u.id,u.username,u.full_name,u.group_name,
                   GROUP_CONCAT(r.name, ', ') AS roles
            FROM users u LEFT JOIN user_roles ur ON ur.user_id=u.id
            LEFT JOIN roles r ON r.id=ur.role_id
            GROUP BY u.id ORDER BY u.id
        """).fetchall()
        role_rows = db.execute("SELECT name,description FROM roles ORDER BY name").fetchall()
        return render_template("users.html", users=rows, roles=role_rows)

    @app.post("/admin/users/<int:user_id>/role")
    @login_required
    @permission_required("users.manage")
    def assign_role(user_id):
        if user_id == g.user["id"]:
            flash("Нельзя менять собственную роль из текущей сессии.", "error")
            return redirect(url_for("users"))
        role_name = request.form.get("role", "")
        db = get_db()
        role = db.execute("SELECT id FROM roles WHERE name=?", (role_name,)).fetchone()
        target = db.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
        if role is None or target is None:
            abort(404)
        if role_name != "admin":
            admins = db.execute("""
                SELECT COUNT(*) AS n FROM user_roles ur
                JOIN roles r ON r.id=ur.role_id WHERE r.name='admin'
            """).fetchone()["n"]
            target_is_admin = db.execute("""
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                WHERE ur.user_id=? AND r.name='admin'
            """, (user_id,)).fetchone()
            if target_is_admin and admins <= 1:
                flash("Нельзя снять роль у последнего администратора.", "error")
                return redirect(url_for("users"))
        db.execute("DELETE FROM user_roles WHERE user_id=?", (user_id,))
        db.execute("INSERT INTO user_roles(user_id,role_id) VALUES(?,?)", (user_id, role["id"]))
        log_action(db, g.user["id"], "assign_role", "user", user_id, role_name)
        db.commit()
        flash("Роль пользователя обновлена.", "success")
        return redirect(url_for("users"))

    @app.route("/admin/access")
    @login_required
    @permission_required("access.read")
    def access_matrix():
        db = get_db()
        roles = db.execute("SELECT id,name,description FROM roles ORDER BY id").fetchall()
        permissions = db.execute("SELECT id,code,description FROM permissions ORDER BY id").fetchall()
        grants = db.execute("SELECT role_id,permission_id FROM role_permissions").fetchall()
        grant_set = {(row["role_id"], row["permission_id"]) for row in grants}
        return render_template("access_matrix.html", roles=roles, permissions=permissions, grants=grant_set)

    @app.route("/audit")
    @login_required
    @permission_required("audit.read")
    def audit():
        rows = get_db().execute("""
            SELECT l.*,u.username FROM audit_log l
            LEFT JOIN users u ON u.id=l.user_id
            ORDER BY l.created_at DESC LIMIT 200
        """).fetchall()
        return render_template("audit.html", rows=rows)

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("error.html", code=403, message="Недостаточно прав для выполнения операции."), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", code=404, message="Запрашиваемая запись не найдена."), 404

    @app.cli.command("init-db")
    def init_command():
        init_db(app)
        seed_demo_data(app)
        print("База данных создана. Демонстрационные пользователи добавлены.")

    return app

app = create_app()
if __name__ == "__main__":
    with app.app_context():
        init_db(app)
        seed_demo_data(app)
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
