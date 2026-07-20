from app.models.user import User
from app.services.auth_service import hash_password


def create_test_user(db_session, username="testuser", password="password123"):
    user = User(
        username=username,
        email=f"{username}@example.com",
        password_hash=hash_password(password),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_register_success(client):
    response = client.post(
        "/auth/register",
        json={"username": "newuser", "email": "new@example.com", "password": "password123"},
    )

    assert response.status_code == 201
    body = response.json()
    assert "access_token" in body
    assert body["user"]["username"] == "newuser"


def test_register_duplicate_username(client, db_session):
    create_test_user(db_session, "taken", "password123")

    response = client.post(
        "/auth/register",
        json={"username": "taken", "email": "different@example.com", "password": "password123"},
    )

    assert response.status_code == 409


def test_register_password_too_short(client):
    response = client.post(
        "/auth/register",
        json={"username": "shortpw", "email": "short@example.com", "password": "abc"},
    )

    assert response.status_code == 422  # fails Pydantic min_length validation


def test_register_invalid_email(client):
    response = client.post(
        "/auth/register",
        json={"username": "bademail", "email": "not-an-email", "password": "password123"},
    )

    assert response.status_code == 422


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_login_success(client, db_session):
    create_test_user(db_session, "testuser", "password123")

    response = client.post(
        "/auth/login", json={"username": "testuser", "password": "password123"}
    )

    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert body["user"]["username"] == "testuser"


def test_login_wrong_password(client, db_session):
    create_test_user(db_session, "testuser", "password123")

    response = client.post(
        "/auth/login", json={"username": "testuser", "password": "wrongpassword"}
    )

    assert response.status_code == 401


def test_login_unknown_user(client):
    response = client.post(
        "/auth/login", json={"username": "ghost", "password": "whatever"}
    )
    assert response.status_code == 401


def test_me_requires_token(client):
    response = client.get("/auth/me")
    assert response.status_code == 403  # HTTPBearer rejects missing credentials


def test_me_with_valid_token(client, db_session):
    create_test_user(db_session, "testuser", "password123")
    login_response = client.post(
        "/auth/login", json={"username": "testuser", "password": "password123"}
    )
    token = login_response.json()["access_token"]

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["username"] == "testuser"
