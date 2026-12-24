-- PostgreSQL reference configuration (not executed by the SQLite demo app).
-- Execute as database owner/administrator after creating the application's tables.
-- The application must SET LOCAL app.user_id / app.group_name after authentication.
-- Use a separate database login, then GRANT that login membership in the matching NOLOGIN role.
CREATE ROLE competition_student NOLOGIN;
CREATE ROLE competition_curator NOLOGIN;
CREATE ROLE competition_organizer NOLOGIN;
CREATE ROLE competition_admin NOLOGIN;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO competition_student, competition_curator, competition_organizer, competition_admin;
ALTER TABLE applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE applications FORCE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;

-- Student: own applications and own user record only.
GRANT SELECT, INSERT ON applications TO competition_student;
GRANT SELECT ON users TO competition_student;
CREATE POLICY applications_student_select ON applications FOR SELECT TO competition_student
 USING (student_id = NULLIF(current_setting('app.user_id', true), '')::bigint);
CREATE POLICY applications_student_insert ON applications FOR INSERT TO competition_student
 WITH CHECK (student_id = NULLIF(current_setting('app.user_id', true), '')::bigint);
CREATE POLICY users_student_self ON users FOR SELECT TO competition_student
 USING (id = NULLIF(current_setting('app.user_id', true), '')::bigint);

-- Curator: records for their own group only.
GRANT SELECT ON applications, users TO competition_curator;
CREATE POLICY users_curator_group ON users FOR SELECT TO competition_curator
 USING (group_name = current_setting('app.group_name', true));
CREATE POLICY applications_curator_group ON applications FOR SELECT TO competition_curator
 USING (EXISTS (SELECT 1 FROM users u WHERE u.id=applications.student_id
                AND u.group_name=current_setting('app.group_name', true)));

-- Organizer: all applications and participant names; update status only.
GRANT SELECT ON applications, users TO competition_organizer;
GRANT UPDATE (status) ON applications TO competition_organizer;
CREATE POLICY applications_organizer_select ON applications FOR SELECT TO competition_organizer USING (true);
CREATE POLICY applications_organizer_update ON applications FOR UPDATE TO competition_organizer USING (true) WITH CHECK (true);
CREATE POLICY users_organizer_select ON users FOR SELECT TO competition_organizer USING (true);

-- Admin: broad operational access without SUPERUSER.
GRANT SELECT, INSERT, UPDATE, DELETE ON users, roles, permissions, user_roles, role_permissions, applications, audit_log TO competition_admin;
CREATE POLICY applications_admin_all ON applications FOR ALL TO competition_admin USING (true) WITH CHECK (true);
CREATE POLICY users_admin_all ON users FOR ALL TO competition_admin USING (true) WITH CHECK (true);
-- Grant required sequence privileges separately if SERIAL/IDENTITY sequences are used.
