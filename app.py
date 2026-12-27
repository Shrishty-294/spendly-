import os
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import CATEGORIES, create_user, get_db, get_user_by_email, init_db, seed_db
from database.queries import (
    delete_expense,
    get_category_breakdown,
    get_expense_by_id,
    get_recent_transactions,
    get_summary_stats,
    insert_expense,
    update_expense,
)
from database.queries import get_user_by_id as get_user_profile

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Decorators                                                          #
# ------------------------------------------------------------------ #

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _resolve_date_range():
    date_from = _parse_date(request.args.get("date_from"))
    date_to = _parse_date(request.args.get("date_to"))

    if date_from is None or date_to is None:
        return None, None

    if date_from > date_to:
        flash("Start date must be before end date.")
        return None, None

    return date_from.isoformat(), date_to.isoformat()


def _preset_ranges():
    today = date.today()
    this_month_start = today.replace(day=1)
    return {
        "this_month": (this_month_start.isoformat(), today.isoformat()),
        # Approximate month windows using fixed day counts, not calendar-accurate.
        "last_3_months": ((today - timedelta(days=90)).isoformat(), today.isoformat()),
        "last_6_months": ((today - timedelta(days=180)).isoformat(), today.isoformat()),
        "all_time": (None, None),
    }


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    if not name or not email or not password:
        return render_template(
            "register.html",
            error="Please fill in all fields.",
            name=name,
            email=email,
        )

    if len(password) < 8:
        return render_template(
            "register.html",
            error="Password must be at least 8 characters.",
            name=name,
            email=email,
        )

    if get_user_by_email(email):
        return render_template(
            "register.html",
            error="An account with this email already exists.",
            name=name,
            email=email,
        )

    password_hash = generate_password_hash(password)
    user_id = create_user(name, email, password_hash)
    session["user_id"] = user_id
    flash(f"Welcome, {name}!")

    return redirect(url_for("profile"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "")
    password = request.form.get("password", "")

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE email = ?", (email,)
    ).fetchone()
    conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error="Invalid email or password")

    session.clear()
    session["user_id"] = user["id"]
    flash(f"Welcome back, {user['name']}!")
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html")


@app.route("/profile")
@login_required
def profile():
    user_id = session["user_id"]
    date_from, date_to = _resolve_date_range()

    user = get_user_profile(user_id)
    summary = get_summary_stats(user_id, date_from, date_to)
    transactions = get_recent_transactions(user_id, date_from=date_from, date_to=date_to)
    categories = get_category_breakdown(user_id, date_from, date_to)

    return render_template(
        "profile.html",
        user=user,
        summary=summary,
        transactions=transactions,
        categories=categories,
        date_from=date_from,
        date_to=date_to,
        presets=_preset_ranges(),
    )


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    if request.method == "GET":
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            date=date.today().isoformat(),
        )

    amount_raw = request.form.get("amount", "")
    category = request.form.get("category", "")
    date_raw = request.form.get("date", "")
    description = request.form.get("description", "").strip() or None

    try:
        amount = float(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error="Please enter a valid amount greater than 0.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    if category not in CATEGORIES:
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error="Please choose a valid category.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    expense_date = _parse_date(date_raw)
    if expense_date is None:
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error="Please enter a valid date.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    if expense_date > date.today():
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error="Date cannot be in the future.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    insert_expense(session["user_id"], amount, category, expense_date.isoformat(), description)
    flash("Expense added.")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(id):
    expense = get_expense_by_id(id, session["user_id"])
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            amount=expense["amount"],
            category=expense["category"],
            date=expense["date"],
            description=expense["description"] or "",
        )

    amount_raw = request.form.get("amount", "")
    category = request.form.get("category", "")
    date_raw = request.form.get("date", "")
    description = request.form.get("description", "").strip() or None

    try:
        amount = float(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            error="Please enter a valid amount greater than 0.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    if category not in CATEGORIES:
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            error="Please choose a valid category.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    expense_date = _parse_date(date_raw)
    if expense_date is None:
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            error="Please enter a valid date.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    if expense_date > date.today():
        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            error="Date cannot be in the future.",
            amount=amount_raw,
            category=category,
            date=date_raw,
            description=description or "",
        )

    update_expense(id, session["user_id"], amount, category, expense_date.isoformat(), description)
    flash("Expense updated.")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
@login_required
def delete_expense_route(id):
    expense = get_expense_by_id(id, session["user_id"])
    if expense is None:
        abort(404)

    delete_expense(id, session["user_id"])
    flash("Expense deleted.")
    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
