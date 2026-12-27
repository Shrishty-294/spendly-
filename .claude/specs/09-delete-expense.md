# Spec: Delete Expense

## Overview

Step 9 lets a logged-in user permanently delete one of their own expenses directly from the profile transaction table. A "Delete" button per row submits a POST request to `/expenses/<id>/delete`; the handler verifies ownership, removes the row from the database, and redirects back to `/profile`. There is no separate confirmation page — a browser-side `confirm()` dialog in the button's `onclick` handler is used to prevent accidental deletions. The existing `get_expense_by_id` helper (from Step 8) is reused for ownership verification, so no new query lookup functions are needed — only a new `delete_expense` mutation helper is added to `database/queries.py`.

## Depends on

Step 1: Database setup (expenses table exists with all required columns)
Step 3: Login / Logout (session["user_id"] is set and enforced)
Step 4 / 5: Profile page renders transactions (the delete button lives there)
Step 8: Edit Expense (introduces `get_expense_by_id`, which this step reuses for the ownership-scoped lookup)

## Routes

- `POST /expenses/<int:id>/delete` – verify ownership, delete the expense, and redirect to `/profile` — logged-in only, owner only

No GET route is added for this step — there is no confirmation page.

## Database changes

No database changes. The expenses table already has all required columns: id, user_id, amount, category, date, description, created_at.

## Templates

- **Create:** none

- **Modify:** `templates/profile.html`
  - Add a "Delete" button next to the existing "Edit" link in each transaction row's Actions cell
  - The Delete button is a `<form method="POST" action="{{ url_for('delete_expense', id=txn['id']) }}">` containing a submit button
  - The form's `onsubmit` attribute calls `return confirm('Delete this expense? This cannot be undone.')` so the request is only sent if the user confirms

## Files to change

- `app.py` – replace the placeholder `delete_expense` route with a full POST-only handler
- `database/queries.py` – add `delete_expense(expense_id, user_id)`
- `templates/profile.html` – add a "Delete" form/button in the Actions cell of each transaction row

## Files to create

None.

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs — raw sqlite3 only via `get_db()`
- Parameterized queries only — never string-format values into SQL
- Foreign keys PRAGMA must be enabled on every connection (already done in `get_db()`)
- The route accepts POST only — no GET handler, no `methods=["GET", "POST"]`
- Unauthenticated access to `POST /expenses/<id>/delete` must redirect to `/login`
- Ownership check: reuse `get_expense_by_id(id, session["user_id"])` from Step 8; if it returns `None` (expense does not exist or belongs to another user), return a 404 — do not leak existence of other users' expenses
- `delete_expense(expense_id, user_id)` must scope its `DELETE FROM expenses WHERE id = ? AND user_id = ?` so a user cannot delete another user's expense, even if the route-level check were ever bypassed (defense in depth, matching Step 8's pattern for `update_expense`)
- After a successful delete, flash a confirmation message (e.g. "Expense deleted.") and redirect to `url_for("profile")`
- The confirm() dialog is a client-side UX guard only, not a security control — the server-side ownership check is what actually protects against unauthorized deletion
- Use CSS variables — never hardcode hex values
- All templates extend `base.html` (profile.html already does; no new template is created)
- No inline styles (the `onsubmit` JS attribute is not a style and is permitted)
- Currency must always display as ₹ — never £ or $

## Definition of done

- Visiting `/expenses/<id>/delete` with GET returns a 405 (method not allowed), since only POST is supported
- POSTing to `/expenses/<id>/delete` while logged out redirects to `/login`
- POSTing to `/expenses/<id>/delete` for an expense that does not belong to the logged-in user returns a 404, and that expense remains in the database unchanged
- POSTing to `/expenses/<id>/delete` for a non-existent expense id returns a 404
- Clicking "Delete" on the profile page shows a browser confirm dialog before submitting
- Confirming the dialog removes the expense from the database and redirects to `/profile`
- Canceling the dialog sends no request and leaves the expense untouched
- After deletion, the expense no longer appears in the profile page's transaction list and the summary stats (count/total/top category) reflect its removal
- Each row in the profile page's transaction table has a working "Delete" button next to "Edit"
