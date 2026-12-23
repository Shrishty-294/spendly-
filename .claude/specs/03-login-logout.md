# Spec: Login and Logout

## Overview

This feature implements session-based authentication for Spendly: a working `POST /login` that verifies a user's email and password against the `users` table and starts a Flask session, and a working `GET /logout` that clears the session. This builds directly on Step 1 (database setup), which created the `users` table and seeded a demo user (`demo@spendly.com` / `demo123`). Registration (creating new users) is out of scope for this step and is expected to be covered by its own spec; this step assumes users already exist in the database (via seeding or a future registration flow).

## Depends on

- Step 1 — Database Setup (`.claude/specs/01-database-setup.md`): requires `get_db()`, the `users` table, and the seeded demo user to already exist.

## Routes

- `GET /login` – renders the login form (already exists in `app.py`, unchanged) – public
- `POST /login` – validates email + password against the `users` table, starts a session on success, re-renders the login form with an error on failure – public
- `GET /logout` – clears the session and redirects to the landing page – logged-in (if not logged in, simply redirects to landing/login without error)

## Database changes

No database changes. `init_db()` and the `users` table schema from Step 1 already support this feature (`email`, `password_hash` columns are sufficient for login). Verified against `database/db.py` — no new tables, columns, or constraints needed.

## Templates

- **Create:** none
- **Modify:**
  - `templates/login.html` – no structural change required; the existing form already posts to `/login` and already renders `{{ error }}` when present
  - `templates/base.html` – update the navbar so it conditionally shows "Sign in" / "Get started" when logged out, versus a "Logout" link (and optionally the user's name) when logged in, based on `session.get('user_id')`

## Files to change

- `app.py` – add `secret_key` configuration (required for Flask sessions), implement `POST /login` logic, implement `GET /logout` logic
- `templates/base.html` – conditional navbar links based on session state

## Files to create

- None

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterized queries only
- Passwords hashed with werkzeug (`generate_password_hash` already used in seeding; use `check_password_hash` to verify on login)
- Use CSS variables – never hardcode hex values
- All templates extend `base.html`
- Use Flask's built-in `session` for auth state (store `user_id` in the session on successful login)
- `app.secret_key` must be set for sessions to work (read from an environment variable with a local dev fallback, not hardcoded as a production secret)
- On failed login, re-render `login.html` with a generic error message (e.g. "Invalid email or password") — never reveal whether the email exists
- `GET /logout` must clear the entire session (`session.clear()`), not just the `user_id` key

## Definition of done

- [ ] Visiting `/login` and submitting the seeded demo credentials (`demo@spendly.com` / `demo123`) logs the user in and redirects away from the login page
- [ ] After logging in, the navbar no longer shows "Sign in" / "Get started" and instead shows a "Logout" option
- [ ] Submitting `/login` with a wrong password shows an "Invalid email or password" error and keeps the user on the login page
- [ ] Submitting `/login` with an email that doesn't exist shows the same generic error (no account-existence leak)
- [ ] Visiting `/logout` while logged in clears the session and the navbar reverts to the logged-out state
- [ ] Visiting `/logout` while already logged out does not throw an error
- [ ] Restarting the Flask app and logging in again still works (session is not tied to a stale server state)
- [ ] All SQL queries involved use parameterized placeholders (`?`), confirmed by reading the diff
