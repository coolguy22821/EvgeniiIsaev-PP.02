import sqlite3
from rbac import has_permission

def test_permission_lookup():
    db=sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE user_roles(user_id INTEGER,role_id INTEGER);
    CREATE TABLE role_permissions(role_id INTEGER,permission_id INTEGER);
    CREATE TABLE permissions(id INTEGER,code TEXT);
    INSERT INTO user_roles VALUES(1,1);
    INSERT INTO role_permissions VALUES(1,1);
    INSERT INTO permissions VALUES(1,'applications.create');
    """)
    assert has_permission(db,1,"applications.create")
    assert not has_permission(db,1,"users.manage")
