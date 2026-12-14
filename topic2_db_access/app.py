import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g
from werkzeug.security import check_password_hash
from database import get_db, init_db, seed_demo_data
from rbac import has_permission, log_action

def create_app(test_config=None):
    app=Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv("FLASK_SECRET_KEY","dev-only-change-me"),
                      DATABASE=os.getenv("DATABASE_PATH",os.path.join(app.instance_path,"topic2.sqlite")))
    if test_config: app.config.update(test_config)
    os.makedirs(app.instance_path,exist_ok=True)
    @app.before_request
    def load_user():
        g.user=None
        if session.get("user_id"):
            g.user=get_db().execute("SELECT id,username,full_name,group_name FROM users WHERE id=?",(session["user_id"],)).fetchone()
    @app.context_processor
    def helpers():
        if not g.get("user"): return {}
        uid=g.user["id"]; db=get_db()
        return {"can_update":has_permission(db,uid,"applications.update_status"),
                "can_manage":has_permission(db,uid,"users.manage"),
                "can_audit":has_permission(db,uid,"audit.read")}
    def login_required(fn):
        @wraps(fn)
        def wrapper(*a,**kw):
            if not g.user: return redirect(url_for("login"))
            return fn(*a,**kw)
        return wrapper
    def permission_required(code):
        def deco(fn):
            @wraps(fn)
            def wrapper(*a,**kw):
                if not g.user: return redirect(url_for("login"))
                if not has_permission(get_db(),g.user["id"],code): abort(403)
                return fn(*a,**kw)
            return wrapper
        return deco
    @app.route("/")
    def index(): return redirect(url_for("dashboard")) if g.user else render_template("index.html")
    @app.route("/login",methods=["GET","POST"])
    def login():
        if request.method=="POST":
            user=get_db().execute("SELECT * FROM users WHERE username=?",(request.form.get("username","").strip(),)).fetchone()
            if user and check_password_hash(user["password_hash"],request.form.get("password","")):
                session.clear(); session["user_id"]=user["id"]
                log_action(get_db(),user["id"],"login","user",user["id"]); get_db().commit()
                return redirect(url_for("dashboard"))
            flash("Неверный логин или пароль.")
        return render_template("login.html")
    @app.route("/logout")
    def logout():
        if g.user:
            log_action(get_db(),g.user["id"],"logout","user",g.user["id"]); get_db().commit()
        session.clear(); return redirect(url_for("index"))
    @app.route("/dashboard")
    @login_required
    def dashboard():
        db=get_db(); uid=g.user["id"]
        if has_permission(db,uid,"applications.read_all"):
            rows=db.execute("SELECT a.*,u.full_name,u.group_name FROM applications a JOIN users u ON u.id=a.student_id ORDER BY a.created_at DESC").fetchall()
        elif has_permission(db,uid,"applications.read_group"):
            rows=db.execute("SELECT a.*,u.full_name,u.group_name FROM applications a JOIN users u ON u.id=a.student_id WHERE u.group_name=? ORDER BY a.created_at DESC",(g.user["group_name"],)).fetchall()
        else:
            rows=db.execute("SELECT a.*,u.full_name,u.group_name FROM applications a JOIN users u ON u.id=a.student_id WHERE a.student_id=? ORDER BY a.created_at DESC",(uid,)).fetchall()
        roles=db.execute("SELECT r.name FROM roles r JOIN user_roles ur ON ur.role_id=r.id WHERE ur.user_id=?",(uid,)).fetchall()
        return render_template("dashboard.html",applications=rows,roles=roles)
    @app.route("/applications/new",methods=["GET","POST"])
    @login_required
    @permission_required("applications.create")
    def new_application():
        if request.method=="POST":
            title=request.form.get("title","").strip()
            if not title: flash("Укажите название проекта.")
            else:
                db=get_db(); cur=db.execute("INSERT INTO applications(student_id,title,description) VALUES(?,?,?)",(g.user["id"],title,request.form.get("description","").strip()))
                log_action(db,g.user["id"],"create","application",cur.lastrowid,"Создана заявка"); db.commit()
                flash("Заявка создана."); return redirect(url_for("dashboard"))
        return render_template("new_application.html")
    @app.route("/applications/<int:application_id>/status",methods=["POST"])
    @login_required
    @permission_required("applications.update_status")
    def update_status(application_id):
        status=request.form.get("status")
        if status not in {"На рассмотрении","Одобрена","Отклонена"}: abort(400)
        db=get_db()
        if not db.execute("SELECT id FROM applications WHERE id=?",(application_id,)).fetchone(): abort(404)
        db.execute("UPDATE applications SET status=? WHERE id=?",(status,application_id))
        log_action(db,g.user["id"],"update_status","application",application_id,status); db.commit()
        flash("Статус обновлён."); return redirect(url_for("dashboard"))
    @app.route("/admin/users")
    @login_required
    @permission_required("users.manage")
    def users():
        rows=get_db().execute("""SELECT u.id,u.username,u.full_name,u.group_name,GROUP_CONCAT(r.name,', ') roles
          FROM users u LEFT JOIN user_roles ur ON ur.user_id=u.id LEFT JOIN roles r ON r.id=ur.role_id
          GROUP BY u.id ORDER BY u.id""").fetchall()
        return render_template("users.html",users=rows)
    @app.route("/audit")
    @login_required
    @permission_required("audit.read")
    def audit():
        rows=get_db().execute("SELECT l.*,u.username FROM audit_log l LEFT JOIN users u ON u.id=l.user_id ORDER BY l.created_at DESC LIMIT 200").fetchall()
        return render_template("audit.html",rows=rows)
    @app.errorhandler(403)
    def forbidden(_): return render_template("error.html",code=403,message="Недостаточно прав."),403
    @app.cli.command("init-db")
    def init_command():
        init_db(app); seed_demo_data(app); print("БД создана, демо-пользователи добавлены.")
    return app
app=create_app()
if __name__=="__main__":
    with app.app_context(): init_db(app); seed_demo_data(app)
    app.run(debug=os.getenv("FLASK_DEBUG")=="1")
