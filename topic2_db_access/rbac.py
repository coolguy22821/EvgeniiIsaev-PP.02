def has_permission(db,user_id,code):
    return db.execute("""SELECT 1 FROM user_roles ur
      JOIN role_permissions rp ON rp.role_id=ur.role_id
      JOIN permissions p ON p.id=rp.permission_id
      WHERE ur.user_id=? AND p.code=? LIMIT 1""",(user_id,code)).fetchone() is not None

def log_action(db,user_id,action,object_type,object_id=None,details=None):
    db.execute("INSERT INTO audit_log(user_id,action,object_type,object_id,details) VALUES(?,?,?,?,?)",
               (user_id,action,object_type,object_id,details))
