from datetime import datetime

from database.db import get_db


def _date_filter_clause(date_from, date_to, params):
    if date_from and date_to:
        params += [date_from, date_to]
        return " AND date >= ? AND date <= ?"
    return ""


def get_recent_transactions(user_id, limit=10, date_from=None, date_to=None):
    conn = get_db()
    query = """
        SELECT id, date, description, category, amount
        FROM expenses
        WHERE user_id = ?
    """
    params = [user_id]
    query += _date_filter_clause(date_from, date_to, params)
    query += " ORDER BY date DESC, id DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def insert_expense(user_id, amount, category, date, description=None):
    conn = get_db()
    cursor = conn.execute(
        """
        INSERT INTO expenses (user_id, amount, category, date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, amount, category, date, description or None),
    )
    expense_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return expense_id


def get_expense_by_id(expense_id, user_id):
    conn = get_db()
    row = conn.execute(
        "SELECT id, amount, category, date, description FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    ).fetchone()
    conn.close()
    if row is None:
        return None
    return dict(row)


def update_expense(expense_id, user_id, amount, category, date, description=None):
    conn = get_db()
    conn.execute(
        """
        UPDATE expenses
        SET amount = ?, category = ?, date = ?, description = ?
        WHERE id = ? AND user_id = ?
        """,
        (amount, category, date, description or None, expense_id, user_id),
    )
    conn.commit()
    conn.close()


def delete_expense(expense_id, user_id):
    conn = get_db()
    conn.execute(
        "DELETE FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    )
    conn.commit()
    conn.close()


def get_user_by_id(user_id):
    conn = get_db()
    row = conn.execute(
        "SELECT name, email, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    if row is None:
        return None
    member_since = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S").strftime("%B %Y")
    return {
        "name": row["name"],
        "email": row["email"],
        "member_since": member_since,
    }


def get_summary_stats(user_id, date_from=None, date_to=None):
    conn = get_db()
    params = [user_id]
    where = "WHERE user_id = ?" + _date_filter_clause(date_from, date_to, params)

    totals = conn.execute(
        f"""
        SELECT COALESCE(SUM(amount), 0) AS total_spent,
               COUNT(*) AS transaction_count
        FROM expenses
        {where}
        """,
        list(params),
    ).fetchone()

    if totals["transaction_count"] == 0:
        conn.close()
        return {"total_spent": 0, "transaction_count": 0, "top_category": "—"}

    top = conn.execute(
        f"""
        SELECT category
        FROM expenses
        {where}
        GROUP BY category
        ORDER BY SUM(amount) DESC
        LIMIT 1
        """,
        list(params),
    ).fetchone()
    conn.close()

    return {
        "total_spent": totals["total_spent"],
        "transaction_count": totals["transaction_count"],
        "top_category": top["category"],
    }


def get_category_breakdown(user_id, date_from=None, date_to=None):
    conn = get_db()
    query = """
        SELECT category, SUM(amount) AS amount
        FROM expenses
        WHERE user_id = ?
    """
    params = [user_id]
    query += _date_filter_clause(date_from, date_to, params)
    query += " GROUP BY category ORDER BY SUM(amount) DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    if not rows:
        return []

    total = sum(row["amount"] for row in rows)
    if total == 0:
        return []

    breakdown = []
    pct_sum = 0
    for row in rows:
        pct = round(row["amount"] / total * 100)
        pct_sum += pct
        breakdown.append({"name": row["category"], "amount": row["amount"], "pct": pct})

    breakdown[0]["pct"] += 100 - pct_sum
    return breakdown
