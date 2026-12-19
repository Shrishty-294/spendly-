# Database Setup — Implementation Plan

## Goal
Implement `database/db.py` per `.claude/specs/01-database-setup.md`: a working SQLite data layer (users + expenses tables), and wire it into `app.py` startup.

## database/db.py
- Add imports: `sqlite3`, `os`, `datetime`, `generate_password_hash` from `werkzeug.security`.
- `get_db()`: connect to `spendly.db` in project root, set `row_factory = sqlite3.Row`, run `PRAGMA foreign_keys = ON`, return connection.
- `init_db()`: open connection via `get_db()`, run `CREATE TABLE IF NOT EXISTS` for `users` and `expenses` with the exact columns/constraints from the spec (users.email UNIQUE, expenses.user_id FK → users.id), commit, close.
- `seed_db()`:
  - Open connection, check `SELECT COUNT(*) FROM users`; if > 0, return early.
  - Insert demo user (name, email `demo@spendly.com`, password hash of `demo123`).
  - Insert 8 sample expenses for that user, spread across the 7 fixed categories (Food, Transport, Bills, Health, Entertainment, Shopping, Other), dates in current month (`YYYY-MM-DD`), at least one per category.
  - Use parameterized queries throughout; commit, close.

## app.py
- Import `get_db`, `init_db`, `seed_db` from `database.db`.
- Inside `with app.app_context():` at startup (before `app.run`), call `init_db()` then `seed_db()`.
- Leave all existing routes untouched.

## Constraints to follow
- No ORM; stdlib `sqlite3` only.
- Parameterized queries only, no string-formatted SQL.
- `amount` stored as REAL.
- Foreign keys enabled on every connection.

## Verification
- Run the app; confirm `spendly.db` is created with both tables.
- Confirm demo user + 8 expenses inserted once, no duplicates on restart.
- Confirm duplicate-email insert and bad-FK insert both raise errors.

## Open question
- Spec says DB file may be `spendly.db` or `expense_tracker.db` — I'll use `spendly.db` to match the app's name unless you prefer otherwise.
