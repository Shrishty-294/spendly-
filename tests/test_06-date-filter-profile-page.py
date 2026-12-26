"""
Tests for Step 6 — Date filter for the profile page.

Scope (per .claude/specs/06-date-filter-profile-page.md):
- No new routes; GET /profile reads optional date_from / date_to query params.
- get_summary_stats, get_recent_transactions, get_category_breakdown in
  database/queries.py gain optional date_from/date_to kwargs.
- Absent/malformed params => fall back to unfiltered ("All Time") behaviour.
- date_from > date_to => fall back to unfiltered + flash "Start date must be before end date."
- Currency must always render as Rupee symbol.
- Auth guard: /profile requires login, even with filter query params attached.

These tests target expected behaviour from the spec only — not any particular
implementation of the filtering logic.
"""

import importlib
import sys
from datetime import date, timedelta

import pytest
from werkzeug.security import generate_password_hash

import database.db as db
import database.queries as queries


# ------------------------------------------------------------------ #
# Fixtures                                                             #
# ------------------------------------------------------------------ #

@pytest.fixture
def temp_db(monkeypatch, tmp_path):
    """Isolated on-disk SQLite DB per test (matches project convention)."""
    db_path = tmp_path / "test_spendly_filter.db"
    monkeypatch.setattr(db, "DB_PATH", str(db_path))
    db.init_db()
    yield str(db_path)


@pytest.fixture
def user_with_dated_expenses(temp_db):
    """
    A user with expenses spread across several months so that "This Month",
    "Last 3 Months", "Last 6 Months", and custom ranges all produce distinct,
    verifiable subsets.
    """
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Filter User", "filter-user@spendly.com", generate_password_hash("testpass123")),
    )
    user_id = cursor.lastrowid

    today = date.today()
    this_month_day = today.replace(day=min(today.day, 28))  # inside current month
    four_months_ago = today - timedelta(days=120)  # outside 3-month window
    eight_months_ago = today - timedelta(days=240)  # outside 6-month window

    sample_expenses = [
        # Inside "This Month" / "Last 3 Months" / "Last 6 Months" / custom-range-recent
        (user_id, 50.00, "Food", this_month_day.isoformat(), "This month groceries"),
        (user_id, 20.00, "Transport", this_month_day.isoformat(), "This month bus fare"),
        # Outside this month, inside last 3 months / last 6 months
        (user_id, 40.00, "Bills", (today - timedelta(days=60)).isoformat(), "Two months ago bill"),
        # Outside last 3 months, inside last 6 months
        (user_id, 30.00, "Health", four_months_ago.isoformat(), "Four months ago pharmacy"),
        # Outside last 6 months entirely — only visible in "All Time"
        (user_id, 99.00, "Shopping", eight_months_ago.isoformat(), "Eight months ago splurge"),
    ]
    conn.executemany(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        sample_expenses,
    )
    conn.commit()
    conn.close()
    return user_id


@pytest.fixture
def user_without_expenses_in_range(temp_db):
    """A user who has expenses, but none fall inside the range under test."""
    conn = db.get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("No Range User", "no-range-user@spendly.com", generate_password_hash("testpass123")),
    )
    user_id = cursor.lastrowid

    far_past = (date.today() - timedelta(days=400)).isoformat()
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        (user_id, 15.00, "Food", far_past, "Very old expense"),
    )
    conn.commit()
    conn.close()
    return user_id


@pytest.fixture
def app(temp_db):
    """Reload the Flask app module against the patched temp DB."""
    sys.modules.pop("app", None)
    import app as flask_app_module

    flask_app_module.app.config["TESTING"] = True
    yield flask_app_module.app
    sys.modules.pop("app", None)


@pytest.fixture
def client(app):
    return app.test_client()


def login_as(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


# ------------------------------------------------------------------ #
# Query-layer tests: get_summary_stats                                 #
# ------------------------------------------------------------------ #

class TestGetSummaryStatsDateFilter:
    def test_no_params_matches_unfiltered_step5_behaviour(self, user_with_dated_expenses):
        unfiltered = queries.get_summary_stats(user_with_dated_expenses)
        explicit_none = queries.get_summary_stats(user_with_dated_expenses, date_from=None, date_to=None)
        assert unfiltered == explicit_none, "No params must behave identically to explicit None/None"
        assert unfiltered["transaction_count"] == 5

    def test_valid_custom_range_filters_totals(self, user_with_dated_expenses):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        stats = queries.get_summary_stats(user_with_dated_expenses, date_from=date_from, date_to=date_to)
        assert stats["transaction_count"] == 2, "Only this-month expenses should be counted"
        assert round(stats["total_spent"], 2) == 70.00

    def test_last_3_months_window(self, user_with_dated_expenses):
        today = date.today()
        date_from = (today - timedelta(days=90)).isoformat()
        date_to = today.isoformat()

        stats = queries.get_summary_stats(user_with_dated_expenses, date_from=date_from, date_to=date_to)
        # this-month (2) + two-months-ago (1) = 3; four/eight months ago excluded
        assert stats["transaction_count"] == 3
        assert round(stats["total_spent"], 2) == 110.00

    def test_last_6_months_window(self, user_with_dated_expenses):
        today = date.today()
        date_from = (today - timedelta(days=180)).isoformat()
        date_to = today.isoformat()

        stats = queries.get_summary_stats(user_with_dated_expenses, date_from=date_from, date_to=date_to)
        # this-month (2) + two-months-ago (1) + four-months-ago (1) = 4; eight months ago excluded
        assert stats["transaction_count"] == 4
        assert round(stats["total_spent"], 2) == 140.00

    def test_all_time_no_params_shows_all_expenses(self, user_with_dated_expenses):
        stats = queries.get_summary_stats(user_with_dated_expenses)
        assert stats["transaction_count"] == 5
        assert round(stats["total_spent"], 2) == 239.00

    def test_no_expenses_in_range_returns_zeroed_result(self, user_without_expenses_in_range):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        stats = queries.get_summary_stats(user_without_expenses_in_range, date_from=date_from, date_to=date_to)
        assert stats == {"total_spent": 0, "transaction_count": 0, "top_category": "—"}


# ------------------------------------------------------------------ #
# Query-layer tests: get_recent_transactions                           #
# ------------------------------------------------------------------ #

class TestGetRecentTransactionsDateFilter:
    def test_no_params_matches_unfiltered_step5_behaviour(self, user_with_dated_expenses):
        unfiltered = queries.get_recent_transactions(user_with_dated_expenses)
        explicit_none = queries.get_recent_transactions(user_with_dated_expenses, date_from=None, date_to=None)
        assert unfiltered == explicit_none
        assert len(unfiltered) == 5

    def test_custom_range_filters_transaction_list(self, user_with_dated_expenses):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        txns = queries.get_recent_transactions(user_with_dated_expenses, date_from=date_from, date_to=date_to)
        assert len(txns) == 2
        for t in txns:
            assert date_from <= t["date"] <= date_to

    def test_ordering_and_limit_unchanged_when_filtered(self, user_with_dated_expenses):
        today = date.today()
        date_from = (today - timedelta(days=180)).isoformat()
        date_to = today.isoformat()

        txns = queries.get_recent_transactions(
            user_with_dated_expenses, limit=2, date_from=date_from, date_to=date_to
        )
        assert len(txns) == 2, "limit must still be respected when a date filter is active"
        dates = [t["date"] for t in txns]
        assert dates == sorted(dates, reverse=True), "ordering must remain most-recent-first"

    def test_no_expenses_in_range_returns_empty_list(self, user_without_expenses_in_range):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        txns = queries.get_recent_transactions(
            user_without_expenses_in_range, date_from=date_from, date_to=date_to
        )
        assert txns == []


# ------------------------------------------------------------------ #
# Query-layer tests: get_category_breakdown                            #
# ------------------------------------------------------------------ #

class TestGetCategoryBreakdownDateFilter:
    def test_no_params_matches_unfiltered_step5_behaviour(self, user_with_dated_expenses):
        unfiltered = queries.get_category_breakdown(user_with_dated_expenses)
        explicit_none = queries.get_category_breakdown(user_with_dated_expenses, date_from=None, date_to=None)
        assert unfiltered == explicit_none
        assert len(unfiltered) == 5  # Food, Transport, Bills, Health, Shopping

    def test_custom_range_filters_categories_and_percentages_sum_to_100(self, user_with_dated_expenses):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        breakdown = queries.get_category_breakdown(user_with_dated_expenses, date_from=date_from, date_to=date_to)
        names = {c["name"] for c in breakdown}
        assert names == {"Food", "Transport"}
        assert sum(c["pct"] for c in breakdown) == 100

    def test_all_time_no_params_includes_all_categories(self, user_with_dated_expenses):
        breakdown = queries.get_category_breakdown(user_with_dated_expenses)
        names = {c["name"] for c in breakdown}
        assert names == {"Food", "Transport", "Bills", "Health", "Shopping"}

    def test_no_expenses_in_range_returns_empty_list(self, user_without_expenses_in_range):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        breakdown = queries.get_category_breakdown(
            user_without_expenses_in_range, date_from=date_from, date_to=date_to
        )
        assert breakdown == []


# ------------------------------------------------------------------ #
# Route-layer tests: GET /profile                                      #
# ------------------------------------------------------------------ #

class TestProfileRouteDateFilter:
    def test_profile_no_query_params_matches_unfiltered_view(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)

        response = client.get("/profile")
        assert response.status_code == 200
        body = response.get_data(as_text=True)

        # All 5 seeded expenses should be reflected (Step 5 parity / "All Time").
        assert "239.00" in body, "Unfiltered total spent should include all expenses"
        assert ">5<" in body, "Unfiltered transaction count should be 5"

    def test_valid_custom_range_filters_rendered_page(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        assert response.status_code == 200
        body = response.get_data(as_text=True)

        assert "70.00" in body, "Filtered total spent should reflect only this month's expenses"
        assert ">2<" in body, "Filtered transaction count should be 2"

    def test_this_month_preset_equivalent_range(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert ">2<" in body
        assert "70.00" in body

    def test_last_3_months_preset_equivalent_range(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        date_from = (today - timedelta(days=90)).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert ">3<" in body
        assert "110.00" in body

    def test_last_6_months_preset_equivalent_range(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        date_from = (today - timedelta(days=180)).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert ">4<" in body
        assert "140.00" in body

    def test_all_time_removes_filter_and_shows_everything(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)

        # Simulate clicking "All Time" after a previous filter: clean /profile URL, no params.
        response = client.get("/profile")
        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert ">5<" in body
        assert "239.00" in body

    def test_date_from_after_date_to_falls_back_to_unfiltered_with_flash(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        bad_from = today.isoformat()
        bad_to = (today - timedelta(days=30)).isoformat()

        response = client.get(f"/profile?date_from={bad_from}&date_to={bad_to}", follow_redirects=True)
        assert response.status_code == 200
        body = response.get_data(as_text=True)

        assert "Start date must be before end date." in body, "Expected flash error message on screen"
        # Falls back to unfiltered ("All Time") data.
        assert ">5<" in body
        assert "239.00" in body

    def test_malformed_date_string_does_not_crash_and_falls_back_to_unfiltered(
        self, client, user_with_dated_expenses
    ):
        login_as(client, user_with_dated_expenses)

        response = client.get("/profile?date_from=not-a-date&date_to=also-not-a-date")
        assert response.status_code == 200, "Malformed dates must not crash the app"
        body = response.get_data(as_text=True)

        assert ">5<" in body
        assert "239.00" in body

    def test_malformed_single_param_falls_back_to_unfiltered(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        valid_to = today.isoformat()

        response = client.get(f"/profile?date_from=nonsense&date_to={valid_to}")
        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert ">5<" in body
        assert "239.00" in body

    def test_no_expenses_in_selected_range_shows_zeroed_state_without_error(
        self, client, user_without_expenses_in_range
    ):
        login_as(client, user_without_expenses_in_range)
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        assert response.status_code == 200
        body = response.get_data(as_text=True)

        assert "0.00" in body, "Expected zeroed total spent"
        assert ">0<" in body, "Expected zero transaction count"
        assert "₹" in body, "Currency symbol should still render even with zero amount"

    def test_currency_symbol_present_regardless_of_filter(self, client, user_with_dated_expenses):
        login_as(client, user_with_dated_expenses)
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        unfiltered = client.get("/profile")
        filtered = client.get(f"/profile?date_from={date_from}&date_to={date_to}")

        assert "₹" in unfiltered.get_data(as_text=True)
        assert "₹" in filtered.get_data(as_text=True)

    def test_profile_with_filter_params_redirects_to_login_when_unauthenticated(self, client):
        today = date.today()
        date_from = today.replace(day=1).isoformat()
        date_to = today.isoformat()

        response = client.get(f"/profile?date_from={date_from}&date_to={date_to}")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_profile_no_params_redirects_to_login_when_unauthenticated(self, client):
        response = client.get("/profile")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
