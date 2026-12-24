import pytest
from app import create_app
from database import init_db, seed_demo_data

@pytest.fixture()
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret-key",
        "DATABASE": str(tmp_path / "test.sqlite"),
    })
    init_db(application)
    seed_demo_data(application)
    yield application

@pytest.fixture()
def client(app):
    return app.test_client()

def sign_in(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)

def test_student_sees_only_own_application(client):
    response = sign_in(client, "student", "stud123")
    assert response.status_code == 200
    assert "Умный кампус" in response.get_data(as_text=True)
    assert "Эко-инициатива" not in response.get_data(as_text=True)

def test_curator_sees_only_group_applications(client):
    response = sign_in(client, "curator", "cur123")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Умный кампус" in body
    assert "Эко-инициатива" not in body

def test_organizer_sees_all_applications(client):
    response = sign_in(client, "organizer", "org123")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Умный кампус" in body
    assert "Эко-инициатива" in body

def test_student_cannot_open_admin_users(client):
    sign_in(client, "student", "stud123")
    response = client.get("/admin/users")
    assert response.status_code == 403

def test_student_cannot_change_application_status(client):
    sign_in(client, "student", "stud123")
    response = client.post("/applications/1/status", data={"status": "Одобрена"})
    assert response.status_code == 403

def test_admin_can_create_user(client):
    sign_in(client, "admin", "admin123")
    response = client.post("/admin/users", data={
        "username": "newstudent", "full_name": "Новый студент",
        "password": "StrongPass123", "group_name": "ИС-23", "role": "student"
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "newstudent" in response.get_data(as_text=True)

def test_organizer_can_update_status(client):
    sign_in(client, "organizer", "org123")
    response = client.post("/applications/1/status", data={"status": "Одобрена"}, follow_redirects=True)
    assert response.status_code == 200
    assert "Одобрена" in response.get_data(as_text=True)
