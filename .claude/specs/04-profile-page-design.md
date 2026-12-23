# Spec: Profile Page Design

## Overview

This feature replaces the `/profile` placeholder (`"Profile page — coming in Step 4"`) with a real, styled profile page: a logged-in-only view that shows the signed-in user's account details (name, email, member-since date) and a summary of their activity (total expenses logged, total amount spent). This is the first page in the app that requires authentication to view, so it also introduces a reusable `login_required` guard that later expense routes (Steps 7–9) will reuse. It builds directly on Steps 1–3, which created the `users`/`expenses` tables and the login/registration/session flow that now redirects here on success.

## Depends on

- Step 1 — Database Setup (`.claude/specs/01-database-setup.md`): requires `get_db()`, the `users` and `expenses` tables.
- Step 2 — Registration (`.claude/specs/02-registration.md`): registration already redirects to `profile` on success.
- Step 3 — Login and Logout (`.claude/specs/03-login-logout.md`): requires `session["user_id"]` to be set on login, and the navbar's session-aware rendering.

## Routes

- `GET /profile` – renders the profile page for the signed-in user (name, email, member-since date, expense count, total spent) – logged-in only (redirects to `GET /login` if no active session)

No other new routes.

## Database changes

No database changes. The `users` table already has `name`, `email`, `created_at`. The profile's activity summary (expense count, total spent) is computed with an aggregate query (`COUNT(*)`, `SUM(amount)`) against the existing `expenses` table, filtered by `user_id`. Verified against `database/db.py` — no new tables, columns, or constraints needed.

## Templates

- **Create:** `templates/profile.html` – profile page: account details card (name, email, member since) + stats summary (number of expenses, total spent)
- **Modify:**
  - `templates/base.html` – add a "Profile" link in the navbar's logged-in branch (next to "Logout"), pointing to `{{ url_for('profile') }}`

## Files to change

- `app.py` – add a `login_required` decorator; replace the `/profile` placeholder with a real implementation that: requires login, fetches the current user's row, fetches their expense count and total via an aggregate query, and renders `profile.html`
- `database/db.py` – add a `get_user_by_id(user_id)` helper and a `get_user_expense_summary(user_id)` helper (returns count and total, using parameterized queries and `COALESCE` so a user with zero expenses gets `0`/`0.0` instead of `NULL`)
- `templates/base.html` – add "Profile" nav link for logged-in users

## Files to create

- `templates/profile.html`

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterized queries only
- Passwords hashed with werkzeug (unchanged by this feature — profile page never displays or edits the password)
- Use CSS variables – never hardcode hex values
- All templates extend `base.html`
- `login_required` must check `session.get("user_id")` and redirect to `url_for("login")` when absent, before any DB query runs
- Format the total spent to 2 decimal places in the template (e.g. `"%.2f"|format(total)`), not via string concatenation in Python
- `created_at` should be displayed in a human-readable form (e.g. "Member since January 2026"), formatted in the route/template, not stored differently in the DB

## Definition of done

- [ ] Visiting `/profile` while logged out redirects to `/login`
- [ ] Logging in with the seeded demo user (`demo@spendly.com` / `demo123`) and visiting `/profile` shows that user's name and email
- [ ] The profile page shows the correct count of expenses and correct total amount spent for the signed-in user, matching what's in `expenses` for that `user_id`
- [ ] A newly registered user with no expenses sees a profile page showing 0 expenses and a total of 0.00, with no error
- [ ] The navbar shows a "Profile" link when logged in, linking to `/profile`
- [ ] The profile page extends `base.html` and uses only CSS variables already defined in `static/css/style.css` (or new ones added to it), no hardcoded hex values
- [ ] All SQL queries added use parameterized placeholders (`?`), confirmed by reading the diff
- [ ] App starts and runs without errors after the change
