import sys

import pytest
from werkzeug.security import generate_password_hash

import database.db as db
import database.queries as queries


# ------------------------------------------------------------------ #
# Fixtures                                                             #
# ------------------------------------------------------------------ #

@pytest.fixture
def temp_db(monkeypatch, tmp_path):
    db_path = tmp_path / "test_spendly.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    yield str(db_path)


def _create_user(name, email, password="demo123"):
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, generate_password_hash(password)),
    )
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


@pytest.fixture
def user(temp_db):
    return _create_user("Demo User", "demo-fixture@spendly.com")


@pytest.fixture
def other_user(temp_db):
    return _create_user("Other User", "other-fixture@spendly.com")


@pytest.fixture
def expense(user):
    """An expense owned by `user`."""
    queries.insert_expense(user, 50.0, "Food", "2026-03-20", "Lunch")
    conn = db.get_db()
    row = conn.execute(
        "SELECT * FROM expenses WHERE user_id = ?", (user,)
    ).fetchone()
    conn.close()
    return row["id"]


@pytest.fixture
def other_expense(other_user):
    """An expense owned by `other_user` (not the primary `user`)."""
    queries.insert_expense(other_user, 75.0, "Bills", "2026-04-01", "Electricity")
    conn = db.get_db()
    row = conn.execute(
        "SELECT * FROM expenses WHERE user_id = ?", (other_user,)
    ).fetchone()
    conn.close()
    return row["id"]


# ------------------------------------------------------------------ #
# Unit tests: database/queries.py                                      #
# ------------------------------------------------------------------ #

def test_get_expense_by_id_valid_owner(user, expense):
    row = queries.get_expense_by_id(expense, user)
    assert row is not None, "Expected a row for the owning user"
    assert row["id"] == expense
    assert row["amount"] == 50.0
    assert row["category"] == "Food"
    assert row["date"] == "2026-03-20"
    assert row["description"] == "Lunch"


def test_get_expense_by_id_wrong_user(other_user, expense):
    row = queries.get_expense_by_id(expense, other_user)
    assert row is None, "Expense belonging to another user must not be returned"


def test_get_expense_by_id_nonexistent(user, temp_db):
    row = queries.get_expense_by_id(999999, user)
    assert row is None, "Non-existent expense id must return None"


def test_update_expense_valid_owner_updates_row(user, expense):
    queries.update_expense(expense, user, 99.0, "Transport", "2026-03-22", "Taxi")

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert row["amount"] == 99.0
    assert row["category"] == "Transport"
    assert row["date"] == "2026-03-22"
    assert row["description"] == "Taxi"


def test_update_expense_wrong_user_leaves_row_unchanged(other_user, expense):
    # other_user does not own `expense`; update must be a no-op.
    queries.update_expense(expense, other_user, 1.0, "Health", "2026-01-01", "Hack")

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert row["amount"] == 50.0, "Amount must remain unchanged"
    assert row["category"] == "Food", "Category must remain unchanged"
    assert row["date"] == "2026-03-20", "Date must remain unchanged"
    assert row["description"] == "Lunch", "Description must remain unchanged"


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
        "amount": "99.0",
        "category": "Transport",
        "date": "2026-03-22",
        "description": "Taxi",
    }
    payload.update(overrides)
    return payload


def login(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


def edit_url(expense_id):
    return f"/expenses/{expense_id}/edit"


# --- GET ------------------------------------------------------------ #

def test_get_edit_expense_redirects_when_unauthenticated(client, expense):
    response = client.get(edit_url(expense))
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_get_edit_expense_authenticated_own_expense(client, user, expense):
    login(client, user)

    response = client.get(edit_url(expense))
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert "<form" in body
    # Pre-filled values from the expense row.
    assert "50.0" in body or "50.00" in body, "Amount should be pre-filled"
    assert "Lunch" in body, "Description should be pre-filled"
    assert "2026-03-20" in body, "Date should be pre-filled"
    # Category pre-selected in the <select>.
    assert 'value="Food" selected' in body or (
        "Food" in body and "selected" in body
    ), "Current category should be pre-selected in the dropdown"


def test_get_edit_expense_other_users_expense_returns_404(client, user, other_expense):
    login(client, user)

    response = client.get(edit_url(other_expense))
    assert response.status_code == 404


def test_get_edit_expense_nonexistent_id_returns_404(client, user, temp_db):
    login(client, user)

    response = client.get(edit_url(999999))
    assert response.status_code == 404


# --- POST ------------------------------------------------------------ #

def test_post_edit_expense_redirects_when_unauthenticated(client, expense):
    response = client.post(edit_url(expense), data=valid_payload())
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_post_edit_expense_valid_data_redirects_and_updates_db(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload())
    assert response.status_code == 302
    assert "/profile" in response.headers["Location"]

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert row["amount"] == 99.0
    assert row["category"] == "Transport"
    assert row["date"] == "2026-03-22"
    assert row["description"] == "Taxi"


def test_post_edit_expense_other_users_expense_returns_404(client, user, other_expense):
    login(client, user)

    response = client.post(edit_url(other_expense), data=valid_payload())
    assert response.status_code == 404

    # Confirm the other user's row was not modified.
    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (other_expense,)).fetchone()
    conn.close()
    assert row["amount"] == 75.0
    assert row["category"] == "Bills"


def test_post_edit_expense_missing_amount(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(amount=""))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()

    # Original row must remain unchanged.
    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()
    assert row["amount"] == 50.0


def test_post_edit_expense_zero_amount(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(amount="0"))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()


def test_post_edit_expense_non_numeric_amount(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(amount="abc"))
    assert response.status_code == 200
    assert "valid amount" in response.get_data(as_text=True).lower()


def test_post_edit_expense_invalid_category(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(category="Crypto"))
    assert response.status_code == 200
    assert "category" in response.get_data(as_text=True).lower()


def test_post_edit_expense_invalid_date(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(date="not-a-date"))
    assert response.status_code == 200
    assert "date" in response.get_data(as_text=True).lower()


def test_post_edit_expense_validation_error_retains_submitted_values(client, user, expense):
    login(client, user)

    response = client.post(
        edit_url(expense),
        data=valid_payload(amount="0", description="Updated desc", category="Health"),
    )
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    # The re-rendered form should retain the submitted (not original) values.
    assert "Updated desc" in body


def test_post_edit_expense_no_description_redirects_and_saves_null(client, user, expense):
    login(client, user)

    response = client.post(edit_url(expense), data=valid_payload(description=""))
    assert response.status_code == 302
    assert "/profile" in response.headers["Location"]

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()
    assert row["description"] is None


# ------------------------------------------------------------------ #
# Template integration: profile page Edit link                        #
# ------------------------------------------------------------------ #

def test_profile_page_contains_edit_link_for_expense(client, user, expense):
    login(client, user)

    response = client.get("/profile")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert edit_url(expense) in body, "Profile page should link to the edit route for each expense"
    assert "Edit" in body, "Profile transaction table should show an Edit action"
