# Spec: Registration

## Overview

This feature implements user registration for Spendly: turning the existing static `/register` form into a working signup flow that creates a new row in the `users` table, hashes the password, and logs the user in via a session. This is the first authentication feature built on top of Step 1's database foundation, and it is the entry point that lets a real (non-seeded) user start using the app.

## Depends on

- Step 1 (Database Setup) — requires `init_db()`, `get_db()`, and the `users` table to already exist.

## Routes

- `GET /register` — renders the registration form — public (already exists, no change to the GET behavior)
- `POST /register` — processes form submission, creates user, starts session — public

## Database changes

No database changes. The `users` table (`id`, `name`, `email`, `password_hash`, `created_at`) already supports registration as defined in `database/db.py`. No new tables, columns, or constraints are needed.

## Templates

- Create: none
- Modify: `templates/register.html` — add display of validation/duplicate-email errors (the `{% if error %}` block already exists and should be reused as-is); no structural changes needed

## Files to change

- `app.py` — change `/register` route to accept `GET` and `POST`; on `POST`, validate input, check for duplicate email, hash password, insert user, set session, redirect
- `database/db.py` — add a `get_user_by_email(email)` helper and a `create_user(name, email, password_hash)` helper (parameterized queries, reusing `get_db()`)

## Files to create

None.

## New dependencies

No new dependencies. Use `werkzeug.security.generate_password_hash` (already used in `database/db.py`) and Flask's built-in `session`.

## Rules for implementation

- No SQLAlchemy or ORMs — use raw `sqlite3` via `database/db.py`.
- Parameterized queries only — never use string formatting or f-strings to build SQL.
- Passwords must be hashed with `werkzeug.security.generate_password_hash` before storing; never store plaintext passwords.
- Use CSS variables already defined in `static/css/style.css` — never hardcode hex values in new markup or styles.
- All templates extend `base.html`.
- Validate on the server: name, email, and password are required; email must be unique (case-insensitive check against existing rows); password must be at least 8 characters (matches the placeholder text already in `register.html`).
- On duplicate email or validation failure, re-render `register.html` with an `error` message and the submitted `name`/`email` preserved in the form (do not repopulate password).
- On success, store the new user's `id` in `session["user_id"]` and redirect to the route that will become the dashboard/profile (use `profile` as the redirect target since it is the next implemented page per the roadmap).
- Flask app must have a `SECRET_KEY` configured for sessions to work; set one in `app.py` if not already present.

## Definition of done

- [ ] Visiting `/register` still renders the existing registration form unchanged.
- [ ] Submitting the form with a new name, unique email, and password ≥ 8 characters creates a new row in `users` with a hashed (not plaintext) password.
- [ ] After successful registration, the browser session contains the new user's id and the user is redirected away from `/register`.
- [ ] Submitting the form with an email that already exists in `users` re-renders `register.html` with an error message and does not create a duplicate row.
- [ ] Submitting the form with a missing name, missing email, or password under 8 characters re-renders `register.html` with an error message and creates no row.
- [ ] Registering two different users in a row succeeds for both and both rows are queryable in `users`.
- [ ] App starts and runs without errors after the change.
