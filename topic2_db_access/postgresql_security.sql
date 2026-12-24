-- PostgreSQL reference configuration (not executed by the SQLite demo app).
-- Run as a database administrator after creating the application's tables.
-- Use a separate database login for each application role in production.

CREATE ROLE competition_student NOLOGIN;
CREATE ROLE competition_curator NOLOGIN;
CREATE ROLE competition_organizer NOLOGIN;
CREATE ROLE competition_admin NOLOGIN;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO competition_student, competition_curator,
  competition_organizer, competition_admin;

-- Students can submit and read their own applications only when the application
-- sets the transaction-local app.user_id value after authenticating the user.
GRANT SELECT, INSERT ON applications TO competition_student;
GRANT SELECT ON users TO competition_student;
ALTER TABLE applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE applications FORCE ROW LEVEL SECURITY;
CREATE POLICY application_student_own ON applications
  FOR SELECT TO competition_student
  USING (student_id = NULLIF(current_setting('app.user_id', true), '')::bigint);
CREATE POLICY application_student_insert_own ON applications
  FOR INSERT TO competition_student
  WITH CHECK (student_id = NULLIF(current_setting('app.user_id', true), '')::bigint);

-- Curators may read applications only for the group assigned in the session.
GRANT SELECT ON applications, users TO competition_curator;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
CREATE POLICY users_curator_group ON users
  FOR SELECT TO competition_curator
  USING (group_name = current_setting('app.group_name', true));
CREATE POLICY applications_curator_group ON applications
  FOR SELECT TO competition_curator
  USING (EXISTS (
    SELECT 1 FROM users u WHERE u.id = applications.student_id
      AND u.group_name = current_setting('app.group_name', true)
  ));

-- Organizers can review all applications and change their status.
GRANT SELECT ON applications, users TO competition_organizer;
GRANT UPDATE (status) ON applications TO competition_organizer;
CREATE POLICY applications_organizer_read ON applications
  FOR SELECT TO competition_organizer USING (true);
CREATE POLICY applications_organizer_update ON applications
  FOR UPDATE TO competition_organizer USING (true) WITH CHECK (true);

-- Administrators have broad operational access. Avoid granting superuser.
GRANT SELECT, INSERT, UPDATE, DELETE ON users, roles, permissions,
  user_roles, role_permissions, applications, audit_log TO competition_admin;
