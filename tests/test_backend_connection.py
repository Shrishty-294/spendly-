import importlib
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
def user_with_expenses(temp_db):
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo-fixture@spendly.com", generate_password_hash("demo123")),
    )
    user_id = cursor.lastrowid

    sample_expenses = [
        (user_id, 45.50, "Food", "2026-01-02", "Groceries"),
        (user_id, 12.00, "Transport", "2026-01-03", "Bus fare"),
        (user_id, 89.99, "Bills", "2026-01-05", "Electricity bill"),
        (user_id, 25.00, "Health", "2026-01-07", "Pharmacy"),
        (user_id, 15.75, "Entertainment", "2026-01-10", "Movie ticket"),
        (user_id, 60.20, "Shopping", "2026-01-12", "Clothes"),
        (user_id, 8.50, "Other", "2026-01-15", "Miscellaneous"),
        (user_id, 32.40, "Food", "2026-01-18", "Dinner out"),
    ]
    conn.executemany(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        sample_expenses,
    )
    conn.commit()
    conn.close()
    return user_id


@pytest.fixture
def user_without_expenses(temp_db):
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("New User", "new@spendly.com", generate_password_hash("newpass123")),
    )
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


# ------------------------------------------------------------------ #
# Unit tests                                                           #
# ------------------------------------------------------------------ #

def test_get_user_by_id_valid(user_with_expenses):
    result = queries.get_user_by_id(user_with_expenses)
    assert result["name"] == "Demo User"
    assert result["email"] == "demo-fixture@spendly.com"
    assert "member_since" in result


def test_get_user_by_id_nonexistent(temp_db):
    assert queries.get_user_by_id(99999) is None


def test_get_summary_stats_with_expenses(user_with_expenses):
    stats = queries.get_summary_stats(user_with_expenses)
    assert round(stats["total_spent"], 2) == 289.34
    assert stats["transaction_count"] == 8
    assert stats["top_category"] == "Bills"


def test_get_summary_stats_no_expenses(user_without_expenses):
    stats = queries.get_summary_stats(user_without_expenses)
    assert stats == {"total_spent": 0, "transaction_count": 0, "top_category": "—"}


def test_get_recent_transactions_with_expenses(user_with_expenses):
    txns = queries.get_recent_transactions(user_with_expenses)
    assert len(txns) == 8
    dates = [t["date"] for t in txns]
    assert dates == sorted(dates, reverse=True)
    for t in txns:
        assert set(t.keys()) == {"date", "description", "category", "amount"}


def test_get_recent_transactions_no_expenses(user_without_expenses):
    assert queries.get_recent_transactions(user_without_expenses) == []


def test_get_category_breakdown_with_expenses(user_with_expenses):
    breakdown = queries.get_category_breakdown(user_with_expenses)
    assert len(breakdown) == 7
    amounts = [c["amount"] for c in breakdown]
    assert amounts == sorted(amounts, reverse=True)
    assert sum(c["pct"] for c in breakdown) == 100
    for c in breakdown:
        assert isinstance(c["pct"], int)


def test_get_category_breakdown_no_expenses(user_without_expenses):
    assert queries.get_category_breakdown(user_without_expenses) == []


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


def test_profile_redirects_when_unauthenticated(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_profile_authenticated_seed_user(client, user_with_expenses):
    with client.session_transaction() as sess:
        sess["user_id"] = user_with_expenses

    response = client.get("/profile")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert "Demo User" in body
    assert "demo-fixture@spendly.com" in body
    assert "₹" in body
    assert "289.34" in body
    assert ">8<" in body
    assert "Bills" in body
