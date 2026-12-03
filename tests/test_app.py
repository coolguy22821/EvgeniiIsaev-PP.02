import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app as app_module

class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.sqlite3"
        app_module.DB_PATH = self.db_path
        self.app = app_module.create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret",
        })
        self.client = self.app.test_client()
        self.app.extensions["init_db"]()

    def tearDown(self):
        self.temp.cleanup()

    @patch("app.notify_group")
    def test_registration_is_saved_and_notification_logged(self, notify):
        notify.return_value = {"status": "demo", "details": "test notification"}
        response = self.client.post("/register", data={
            "full_name": "Иванов Иван",
            "group_name": "ИС-21",
            "email": "ivan@example.com",
            "competition_name": "Конкурс проектов",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.app.extensions["connect_db"]() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM registrations").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM notification_log").fetchone()[0], 1)
        notify.assert_called_once()

    def test_invalid_form_not_saved(self):
        response = self.client.post("/register", data={"full_name": "Иван"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.app.extensions["connect_db"]() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM registrations").fetchone()[0], 0)

    def test_admin_requires_login(self):
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 302)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json["status"], "ok")

if __name__ == "__main__":
    unittest.main()
