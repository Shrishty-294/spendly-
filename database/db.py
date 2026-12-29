import os
import sqlite3
from datetime import date

from werkzeug.security import generate_password_hash

DB_PATH = os.environ.get(
    "DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "spendly.db"),
)

CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            description TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )
    conn.commit()
    conn.close()


def get_user_by_email(email):
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
        (email,),
    ).fetchone()
    conn.close()
    return user


def create_user(name, email, password_hash):
    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, password_hash),
    )
    user_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return user_id


def get_user_by_id(user_id):
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    return user


def get_user_expense_summary(user_id):
    conn = get_db()
    summary = conn.execute(
        """
        SELECT COALESCE(COUNT(*), 0) AS count, COALESCE(SUM(amount), 0.0) AS total
        FROM expenses
        WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()
    conn.close()
    return summary


def seed_db():
    conn = get_db()

    existing = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()
    if existing["count"] > 0:
        conn.close()
        return

    password_hash = generate_password_hash("demo123")
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo@spendly.com", password_hash),
    )
    user_id = cursor.lastrowid

    today = date.today()
    month_prefix = today.strftime("%Y-%m")

    sample_expenses = [
        (user_id, 45.50, "Food", f"{month_prefix}-02", "Groceries"),
        (user_id, 12.00, "Transport", f"{month_prefix}-03", "Bus fare"),
        (user_id, 89.99, "Bills", f"{month_prefix}-05", "Electricity bill"),
        (user_id, 25.00, "Health", f"{month_prefix}-07", "Pharmacy"),
        (user_id, 15.75, "Entertainment", f"{month_prefix}-10", "Movie ticket"),
        (user_id, 60.20, "Shopping", f"{month_prefix}-12", "Clothes"),
        (user_id, 8.50, "Other", f"{month_prefix}-15", "Miscellaneous"),
        (user_id, 32.40, "Food", f"{month_prefix}-18", "Dinner out"),
    ]

    conn.executemany(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        sample_expenses,
    )

    conn.commit()
    conn.close()
