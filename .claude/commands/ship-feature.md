---

description: Commits, pushes, opens a PR for, and (with approval) merges and cleans up the current Spendly feature branch. Usage e.g. /ship-feature 09-delete-expense
argument-hint: "Spec name e.g. 09-delete-expense"
allowed-tools: Bash(git:*), Bash(gh:*), Read, Glob

---

Ship the feature specified in $ARGUMENTS: commit, push, open a PR, and — only after explicit user approval — merge and clean up.

If no argument is provided, stop immediately and say: "Please provide a spec name. Usage: /ship-feature e.g. /ship-feature 09-delete-expense"

If `.claude/specs/$ARGUMENTS.md` does not exist, stop immediately and say: "Spec file not found at .claude/specs/$ARGUMENTS.md. Please check the spec name and try again."

## Step 1 – Identify the current branch

Run `git branch --show-current`.

If the current branch is `main` or `master`, stop immediately and say: "You're on the main branch. Switch to the feature branch for $ARGUMENTS before running /ship-feature."

## Step 2 – Review changes

Run `git status` to see untracked files.
Run `git diff` for unstaged changes.
Run `git diff --staged` for staged changes.

If all three show no changes at all (nothing staged, unstaged, or untracked), stop immediately and say: "No changes detected on this branch. Nothing to ship."

## Step 3 – Read the spec

Read `.claude/specs/$ARGUMENTS.md` to understand what this feature does. Use its title and Overview section to inform the commit message and PR description — do not guess at scope from the diff alone.

## Step 4 – Generate a commit message

Write a Conventional Commit message (`feat: ...`, `fix: ...`, etc.) based on the spec's title and Overview, and the actual files changed. Keep the summary line under 72 characters. Do not invent scope the diff doesn't support.

## Step 5 – Stage and commit

Stage only files relevant to this feature (the implementation, templates, styles, tests, and the spec file itself). Do not stage unrelated files you did not expect to see — if `git status` shows anything surprising, stop and ask the user before adding it.

Commit with the generated message.

## Step 6 – Push the branch

Push the current branch to `origin` with `-u` if it has no upstream yet.

## Step 7 – Create a Pull Request

Check for a PR template at `pull_request_template.md` or under `.github/PULL_REQUEST_TEMPLATE/` and use it if present.

Open a PR from the current branch into `main` using `gh pr create`, with:
- Title: the commit summary line
- Body: a short Summary section (bullet points from the spec's Overview and what changed) and a Test plan section (checklist of what was verified — reuse test results already known from this session if available, otherwise state what still needs manual verification)

Report the PR URL to the user.

## Step 8 – Wait for merge approval

Do NOT merge the PR automatically. Tell the user the PR is open and ask:

"Do you want me to merge this PR now?"

Wait for explicit user confirmation before running any merge command.

## Step 9 – Merge (only after approval)

Once the user explicitly approves, merge the PR with `gh pr merge` (prefer a merge strategy consistent with recent merges in this repo's history — check `git log --merges -5` if unsure).

## Step 10 – Clean up

After a successful merge:
- Switch to `main`
- Pull the latest `main`

### Step 10a – Verify the merge before deleting anything

Do NOT delete either feature branch until every check below passes. Run them in order and report the result of each:

1. **PR merged on GitHub** — run `gh pr view <PR number or branch> --json state,mergedAt` (or `gh pr view` on the feature branch) and confirm `state` is `MERGED`.
2. **Merge commit present on local main** — get the PR's merge commit SHA (from the `gh pr view` output, e.g. `mergeCommit.oid`, or `gh pr view --json mergeCommit`) and confirm it is an ancestor of the current `main` with `git merge-base --is-ancestor <sha> main`, or confirm it appears in `git log main --oneline` / `git log -1 --format=%H main` as expected.
3. **Local main synchronized with origin/main** — run `git rev-parse main` and `git rev-parse origin/main` and confirm they are equal (after the pull in this step, they should match exactly).
4. **Working tree clean** — run `git status` and confirm there are no staged, unstaged, or untracked changes.

If any check fails, STOP immediately: do not delete the local or remote feature branch, and explain to the user exactly which check failed and what you observed (e.g. "PR state is OPEN, not MERGED" or "origin/main is ahead of local main by N commits — pull may have failed").

Report all four verification results to the user before proceeding, even when they all pass.

### Step 10b – Delete the branches (only if every check in 10a passed)

- Delete the local feature branch
- Delete the remote feature branch if it still exists (GitHub may auto-delete it on merge)

Report what was cleaned up.

## Rules

- Do NOT commit, push, open a PR, merge, or delete any branch without the explicit confirmations described above
- Do NOT merge the PR without an explicit "yes" from the user — a request to open the PR is not approval to merge it
- Do NOT stage files the user hasn't been shown, when `git status` reveals anything unexpected
- Do NOT force-push, force-delete, or skip hooks at any step
- Do NOT run any step out of order — each step depends on the previous one succeeding
- Do NOT delete the local or remote feature branch until all four checks in Step 10a have passed — if any check fails, stop and report the problem instead of deleting anything
- If `gh` is unavailable or any GitHub API call fails, report the exact error and stop — do not fall back to another method of opening or merging the PR
