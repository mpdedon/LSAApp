# Audit baseline and first P0 candidate — 11 November 2026

## Evidence and baseline

The user supplied a focused regression audit and the 10 November 2026 growth/codebase audit, including instructions to begin Phase 0 and the first P0 fix. Historical reports are backlog evidence, not proof of current fixes or deployment.

Local HEAD: `3533e6ee08c5e54cf1f7db3e826211d9259ba2d0`.
Before this work, ten tracked files had uncommitted edits: guardian forms/views, teacher forms/views, core signals/views/views_user_accounts, account-detail and setup-dashboard templates, and root URLs. Three untracked scripts were present: `fix_template_encoding.py`, `gen_update_pages.py`, and `gen_wizards.py`. These were preserved. No prior workflow patch was found by the repository filename search. No repository AGENTS.md was found by that search. Remote PRs, deployed revision, live site and database state were not verified.

Current routing in `lsalms/urls.py` binds academy discovery, detail, confirmation and subscription to the handlers modified here. Course enrollment is unique per student/course; `is_active()` requires an expiry for external courses. Course publication signals auto-enrol internal school courses and were left unchanged. Existing CI provisions PostgreSQL and runs system checks and Django tests; this is configuration evidence, not a current passing run.

## First P0 candidate: paid subscription simulation

Source before change: the subscription POST fetched an external course without checking publication, treated payment as successful, and used `update_or_create` to reset the expiry to today plus 365 days. Any eligible student could obtain paid access without settlement, and repeat requests could extend an existing expiry. Confirmation also read a nonexistent `subscription_fee` attribute and could label a paid course free.

Candidate changes:

- Paid POST redirects to confirmation without creating or updating enrollment. It clearly states payment is unavailable and access is unchanged.
- Free POST accepts only published external courses, uses `get_or_create`, and preserves existing expiry on retry. The prior one-year initial free access period is retained. Expired existing enrollment is not silently renewed.
- A shared queryset mixin restricts academy listing, sales and confirmation to published external courses.
- Confirmation redirects users lacking a student profile instead of raising a missing-related-object error.
- Paid confirmation shows an admissions link, no checkout form, no invented price or access period. No enquiry is recorded merely by visiting or clicking this link.

Files: `lsalms/views.py`, `lsalms/tests.py`, `lsalms/templates/academy/course_detail.html`, `lsalms/templates/academy/subscription_confirm.html`.

No schema migration, ledger change, outbound message, payment integration or deployment. Existing paid enrollments are preserved: their validity cannot be reconstructed from the simulation and must be reconciled separately against payment evidence.

## Verification status

`git diff --check` passed. New regression tests cover paid creation and expiry preservation, free enrollment/retries, nonpublic direct requests, catalogue filtering, missing student profile, GET rejection, anonymous requests, CSRF and paid confirmation text.

Runtime verification is BLOCKED. The project's Python executable returned Access denied; the request to run it with elevated permission was rejected. No failing-before or passing-after Django result, Python compilation, rendered browser check or PostgreSQL test is claimed. Do not label this patch regression-safe or released.

Once execution is permitted, from the repository root in PowerShell:

```powershell
.\lsa_env\Scripts\python.exe manage.py test lsalms.tests.AcademySubscriptionSafetyTests --verbosity 2
.\lsa_env\Scripts\python.exe manage.py test lsalms --verbosity 2
.\lsa_env\Scripts\python.exe manage.py check
```

Use an isolated test PostgreSQL database and synthetic users. The focused suite should fail on the original handler for paid creation, expiry mutation and nonpublic access. Inspect actual output before recording pass/fail. Follow with the full changed-area suite and browser checks of paid/free confirmation. The project test runner must have permission to create its test database; do not point operational scripts at production.

Rollback: revert only this candidate's four LMS file changes, preserving pre-existing work. That restores the unsafe simulation, so disable the subscription route if rollback is necessary. This document is a status record, not release approval.

## Reconciled backlog

| Work | Current evidence | Status / next proof |
| --- | --- | --- |
| Paid simulation and public academy boundaries | Inspected current source; candidate prepared above | Await runtime tests and review |
| Private course/lesson access | Current detail handlers can continue without enrollment | Open P0; direct-route role/expiry matrix before fix |
| Guardian permission mixin order | Both guardian directory/bulk-action classes still put View first | Open; verify routed permissions and denied-request data invariance |
| Prior academic/finance patch | Historical chat reports 110 SQLite tests for an earlier version; combined patch not retested and remote branch write failed | Unreconciled; obtain exact patch and compare against local modifications |
| Submission identity, ownership and routing | Historical focused audit | Recheck effective routes, then role/attempt tests |
| Payment/receipt rollback, retries, concurrency and rollover | Historical focused audit | Recheck services/signals; require PostgreSQL failure/concurrency evidence |
| Reorder ownership/signatures | Historical cross-system audit | Open; trace every routed reorder handler before writes |
| Registration and admin question-copy failure recovery | Historical focused audit | Reconcile local edits; require browser and validation failure tests |
| Durable enquiries/programme destinations | Historical growth audit | Next release; deduplication, persistence before notifications and owner queue |
| Framework upgrade, metadata, sitemap, accessibility, analytics | Historical growth audit | Separate reviewable changes after access controls; verify current official guidance when implementing |

Track each finding as reported → reproduced → patched locally → tested (named revision/database) → merged → deployed → verified in deployment. These stages are distinct. This candidate has reached patched locally only.
