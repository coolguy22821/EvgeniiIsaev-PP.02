import os
import sqlite3
from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, full_name TEXT NOT NULL, group_name TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS roles(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS permissions(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_roles(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, role_id INTEGER REFERENCES roles(id) ON DELETE CASCADE, PRIMARY KEY(user_id,role_id));
CREATE TABLE IF NOT EXISTS role_permissions(role_id INTEGER REFERENCES roles(id) ON DELETE CASCADE, permission_id INTEGER REFERENCES permissions(id) ON DELETE CASCADE, PRIMARY KEY(role_id,permission_id));
CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL, description TEXT, status TEXT NOT NULL DEFAULT 'На рассмотрении', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL, object_type TEXT NOT NULL, object_id INTEGER, details TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
PERMISSIONS = {
 "users.manage":"Управление пользователями",
 "applications.read_all":"Просмотр всех заявок",
 "applications.read_group":"Просмотр заявок своей группы",
 "applications.read_own":"Просмотр собственных заявок",
 "applications.create":"Создание заявки",
 "applications.update_status":"Изменение статуса заявки",
 "audit.read":"Просмотр журнала действий"
}
ROLES = {
 "admin":("Администратор",list(PERMISSIONS)),
 "organizer":("Организатор",["applications.read_all","applications.update_status","audit.read"]),
 "curator":("Куратор группы",["applications.read_group","audit.read"]),
 "student":("Студент",["applications.read_own","applications.create"])
}
DEMO_USERS = [
 ("admin","admin123","Администратор системы",None,"admin"),
 ("organizer","org123","Организатор конкурса",None,"organizer"),
 ("curator","cur123","Куратор группы ИС-21","ИС-21","curator"),
 ("student","stud123","Студент Иванов","ИС-21","student"),
 ("student2","stud123","Студент Петров","ИС-22","student")
]
def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(current_app.config["DATABASE"]), exist_ok=True)
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db
def close_db(_=None):
    db=g.pop("db",None)
    if db is not None: db.close()
def init_db(app):
    with app.app_context():
        db=get_db(); db.executescript(SCHEMA); db.commit()
        app.teardown_appcontext(close_db)
def seed_demo_data(app):
    with app.app_context():
        db=get_db()
        for code,desc in PERMISSIONS.items():
            db.execute("INSERT OR IGNORE INTO permissions(code,description) VALUES(?,?)",(code,desc))
        for key,(desc,codes) in ROLES.items():
            db.execute("INSERT OR IGNORE INTO roles(name,description) VALUES(?,?)",(key,desc))
            rid=db.execute("SELECT id FROM roles WHERE name=?",(key,)).fetchone()["id"]
            for code in codes:
                pid=db.execute("SELECT id FROM permissions WHERE code=?",(code,)).fetchone()["id"]
                db.execute("INSERT OR IGNORE INTO role_permissions VALUES(?,?)",(rid,pid))
        for username,password,fullname,group_name,role in DEMO_USERS:
            db.execute("INSERT OR IGNORE INTO users(username,password_hash,full_name,group_name) VALUES(?,?,?,?)",(username,generate_password_hash(password),fullname,group_name))
            uid=db.execute("SELECT id FROM users WHERE username=?",(username,)).fetchone()["id"]
            rid=db.execute("SELECT id FROM roles WHERE name=?",(role,)).fetchone()["id"]
            db.execute("INSERT OR IGNORE INTO user_roles VALUES(?,?)",(uid,rid))
        if db.execute("SELECT COUNT(*) n FROM applications").fetchone()["n"]==0:
            for username,title,desc in [("student","Умный кампус","Сервис для студентов"),("student2","Эко-инициатива","Раздельный сбор отходов")]:
                uid=db.execute("SELECT id FROM users WHERE username=?",(username,)).fetchone()["id"]
                db.execute("INSERT INTO applications(student_id,title,description) VALUES(?,?,?)",(uid,title,desc))
        db.commit()
