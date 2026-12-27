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

def test_delete_expense_valid_owner_removes_row(user, expense):
    queries.delete_expense(expense, user)

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert row is None, "Expense row must be removed from the database"


def test_delete_expense_wrong_user_leaves_row_unchanged(other_user, expense):
    # other_user does not own `expense`; delete must be a no-op (defense in depth).
    queries.delete_expense(expense, other_user)

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert row is not None, "Expense must remain in the database"
    assert row["amount"] == 50.0
    assert row["category"] == "Food"
    assert row["date"] == "2026-03-20"
    assert row["description"] == "Lunch"


def test_delete_expense_nonexistent_id_is_noop(user, temp_db):
    # Deleting an id that does not exist must not raise and must not affect other rows.
    queries.delete_expense(999999, user)

    conn = db.get_db()
    count = conn.execute("SELECT COUNT(*) AS c FROM expenses").fetchone()["c"]
    conn.close()

    assert count == 0


def test_delete_expense_does_not_affect_other_rows(user, expense, other_user, other_expense):
    queries.delete_expense(expense, user)

    conn = db.get_db()
    remaining = conn.execute("SELECT * FROM expenses WHERE id = ?", (other_expense,)).fetchone()
    deleted = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()

    assert deleted is None, "Target expense must be deleted"
    assert remaining is not None, "Other user's expense must be untouched"
    assert remaining["amount"] == 75.0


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


def login(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


def delete_url(expense_id):
    return f"/expenses/{expense_id}/delete"


# --- Method guard ----------------------------------------------------- #

def test_get_delete_expense_returns_405(client, user, expense):
    login(client, user)

    response = client.get(delete_url(expense))
    assert response.status_code == 405, "GET is not supported; only POST is allowed"

    # Row must remain untouched since no deletion occurred.
    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()
    assert row is not None


def test_get_delete_expense_returns_405_when_unauthenticated(client, expense):
    # Method-not-allowed should take effect regardless of auth state.
    response = client.get(delete_url(expense))
    assert response.status_code == 405


# --- Auth guard --------------------------------------------------------- #

def test_post_delete_expense_redirects_when_unauthenticated(client, expense):
    response = client.post(delete_url(expense))
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]

    # Row must remain untouched.
    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()
    assert row is not None, "Expense must not be deleted while unauthenticated"


# --- Happy path ----------------------------------------------------------- #

def test_post_delete_expense_valid_owner_redirects_and_removes_row(client, user, expense):
    login(client, user)

    response = client.post(delete_url(expense))
    assert response.status_code == 302
    assert "/profile" in response.headers["Location"]

    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense,)).fetchone()
    conn.close()
    assert row is None, "Expense must be removed from the database after delete"


def test_post_delete_expense_flashes_confirmation_message(client, user, expense):
    login(client, user)

    response = client.post(delete_url(expense), follow_redirects=True)
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "deleted" in body.lower(), "A flash confirmation message should be shown after deletion"


# --- Ownership / not-found handling --------------------------------------- #

def test_post_delete_expense_other_users_expense_returns_404(client, user, other_expense):
    login(client, user)

    response = client.post(delete_url(other_expense))
    assert response.status_code == 404

    # Confirm the other user's row was not deleted.
    conn = db.get_db()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (other_expense,)).fetchone()
    conn.close()
    assert row is not None, "Other user's expense must remain in the database"
    assert row["amount"] == 75.0
    assert row["category"] == "Bills"


def test_post_delete_expense_nonexistent_id_returns_404(client, user, temp_db):
    login(client, user)

    response = client.post(delete_url(999999))
    assert response.status_code == 404


# ------------------------------------------------------------------ #
# Template integration: profile page Delete button + post-delete state #
# ------------------------------------------------------------------ #

def test_profile_page_contains_delete_form_for_expense(client, user, expense):
    login(client, user)

    response = client.get("/profile")
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert delete_url(expense) in body, "Profile page should have a delete form/action for each expense"
    assert "Delete" in body, "Profile transaction table should show a Delete action"


def test_profile_page_removes_expense_from_list_after_delete(client, user, expense):
    login(client, user)

    # Sanity check: expense appears before deletion.
    pre = client.get("/profile").get_data(as_text=True)
    assert "Lunch" in pre

    response = client.post(delete_url(expense), follow_redirects=True)
    assert response.status_code == 200

    body = response.get_data(as_text=True)
    assert "Lunch" not in body, "Deleted expense's description must no longer appear in the transaction list"
    assert delete_url(expense) not in body, "Deleted expense's delete action must no longer appear"


def test_profile_page_summary_stats_reflect_deletion(client, user, expense):
    login(client, user)

    # Add a second expense so the summary stats are non-trivial before deletion.
    queries.insert_expense(user, 25.0, "Transport", "2026-03-21", "Bus")

    before = client.get("/profile").get_data(as_text=True)
    assert "₹75.00" in before or "75.0" in before or "75" in before, (
        "Summary total before deletion should reflect both expenses (50 + 25 = 75)"
    )

    response = client.post(delete_url(expense), follow_redirects=True)
    assert response.status_code == 200
    after = response.get_data(as_text=True)

    # After deleting the 50.0 "Food" expense, only the 25.0 "Transport" expense remains.
    assert "₹25.00" in after or "25.0" in after, (
        "Summary total after deletion should reflect only the remaining expense (25)"
    )
    assert "₹" in after, "Currency must always display as the rupee symbol"


# ------------------------------------------------------------------ #
# Edge cases                                                           #
# ------------------------------------------------------------------ #

def test_post_delete_expense_non_integer_id_returns_404(client, user):
    login(client, user)

    response = client.post("/expenses/not-an-id/delete")
    assert response.status_code == 404, "Non-integer id in the URL should not match the int converter"


def test_post_delete_expense_twice_second_call_returns_404(client, user, expense):
    login(client, user)

    first = client.post(delete_url(expense))
    assert first.status_code == 302

    second = client.post(delete_url(expense))
    assert second.status_code == 404, "Deleting an already-deleted expense must 404, not error"


@pytest.mark.parametrize("injection_id", ["1 OR 1=1", "1; DROP TABLE expenses;--"])
def test_post_delete_expense_sql_injection_attempt_in_id_returns_404(client, user, injection_id):
    login(client, user)

    conn = db.get_db()
    count_before = conn.execute("SELECT COUNT(*) AS c FROM expenses").fetchone()["c"]
    conn.close()

    response = client.post(f"/expenses/{injection_id}/delete")
    assert response.status_code == 404, "Malicious id strings must not match the int converter"

    # Table must still exist and be queryable (not dropped), and no rows removed.
    conn = db.get_db()
    count_after = conn.execute("SELECT COUNT(*) AS c FROM expenses").fetchone()["c"]
    conn.close()
    assert count_after == count_before
