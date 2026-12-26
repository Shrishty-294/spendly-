import sys

import pytest
from werkzeug.security import generate_password_hash

import database.db as db
import database.queries as queries


@pytest.fixture
def temp_db(monkeypatch, tmp_path):
    db_path = tmp_path / "test_spendly.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    yield str(db_path)


@pytest.fixture
def user(temp_db):
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo-fixture@spendly.com", generate_password_hash("demo123")),
    )
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


# ------------------------------------------------------------------ #
# Unit tests                                                           #
# ------------------------------------------------------------------ #

def test_insert_expense_valid(user):
    queries.insert_expense(user, 50.0, "Food", "2026-03-20", "Lunch")

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE user_id = ?", (user,)).fetchone()
    conn.close()

    assert row["amount"] == 50.0
    assert row["category"] == "Food"
    assert row["date"] == "2026-03-20"
    assert row["description"] == "Lunch"


def test_insert_expense_no_description(user):
    queries.insert_expense(user, 20.0, "Transport", "2026-03-21", None)

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE user_id = ?", (user,)).fetchone()
    conn.close()

    assert row["description"] is None


# ------------------------------------------------------------------ #
# Route tests                                                          #
# ------------------------------------------------------------------ #

@pytest.fixture
def app(temp_db):
    sys.modules.pop("app", None)
    import app as flask_app_module

    flask_app_module.app.config["TESTING"] = True
    yield flask_app_module.app
    sys.modules.pop("app", None)


@pytest.fixture
def client(app):
    return app.test_client()


def valid_payload(**overrides):
    payload = {
        "amount": "50.0",
        "category": "Food",
        "date": "2026-03-20",
        "description": "Lunch",
    }
    payload.update(overrides)
    return payload


def test_get_add_expense_redirects_when_unauthenticated(client):
    response = client.get("/expenses/add")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_get_add_expense_authenticated(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.get("/expenses/add")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    for category in db.CATEGORIES:
        assert category in body
    assert "<form" in body
    assert 'method="POST"' in body


def test_post_add_expense_redirects_when_unauthenticated(client):
    response = client.post("/expenses/add", data=valid_payload())
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_post_add_expense_valid(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload())
    assert response.status_code == 302
    assert "/profile" in response.headers["Location"]

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE user_id = ?", (user,)).fetchone()
    conn.close()
    assert row is not None
    assert row["amount"] == 50.0
    assert row["category"] == "Food"


def test_post_add_expense_missing_amount(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(amount=""))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()


def test_post_add_expense_zero_amount(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(amount="0"))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()


def test_post_add_expense_non_numeric_amount(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(amount="abc"))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()


def test_post_add_expense_invalid_category(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(category="Crypto"))
    assert response.status_code == 200
    assert "category" in response.get_data(as_text=True).lower()


def test_post_add_expense_invalid_date(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(date="not-a-date"))
    assert response.status_code == 200
    assert "date" in response.get_data(as_text=True).lower()


def test_post_add_expense_no_description(client, user):
    with client.session_transaction() as sess:
        sess["user_id"] = user

    response = client.post("/expenses/add", data=valid_payload(description=""))
    assert response.status_code == 302
    assert "/profile" in response.headers["Location"]

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE user_id = ?", (user,)).fetchone()
    conn.close()
    assert row["description"] is None
