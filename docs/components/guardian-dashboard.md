# Guardian Dashboard

## Purpose

The guardian dashboard is the family-facing workspace for monitoring each linked student. It preserves access to academic actions, attendance, assignments, assessments, exams, fees, receipts, reports, LMS progress, messages, school notices, profile editing, and logout.

## Information Architecture

The dashboard uses one child selector rather than nested child and section tabs.

- The family header identifies the guardian, active academic period, and the current calendar week within an active term. The status strip surfaces the number of children, actions requiring attention, unread messages, and current-term family balance.
- The left rail switches the active child.
- The active child workspace uses in-page navigation for Today, Learning, Finance and Reports, and Courses.
- Academic alerts remain global because an action can relate to any linked child.
- Messages and school notices are shared family services, rendered once after the child workspace instead of once for every child.

This structure is responsive: the desktop rail becomes a horizontally scrollable child selector on smaller screens, while the section navigation remains horizontally usable without squeezing labels.

## Safety and Correctness Repairs

- Availability alerts now use the corresponding `start_*` route and child ID. They no longer link to submission endpoints with a task ID.
- Completed tasks are excluded from action-required alerts.
- Recent result updates use the correct submission result routes.
- The dashboard profile control uses the guardian's self-service profile route, not an admin-only guardian update route.
- The dashboard renders actual message threads and uses one communication center, preventing duplicated inboxes for multi-child families.
- Session report labels use the session attached to the sessional result.
- LMS grades are no longer recalculated or written during dashboard GET requests.
- Per-student dashboard maps use student profile IDs consistently for finance, receipts, attendance, and the related templates.

## UI Direction

The 2026 workspace uses a high-contrast evergreen, teal, gold, and coral palette with compact 6-8px surfaces, clear numeric status cards, sticky child navigation on desktop, keyboard-accessible Bootstrap tabs, and icon-only profile/logout controls with accessible labels and browser tooltips. Existing task, receipt, report, course, and message actions retain their original routes and permissions.

## Shared Navigation and Visual Refinement

The shared base navbar now uses a solid light surface on guardian, teacher, student, and other standard pages. Its links, account control, and mobile menu use dark evergreen text with visible hover and focus states. The transparent, light-text navbar is reserved for the public home page hero only; the shared scroll script now preserves that boundary.

The action center now presents two visible streams rather than nested tabs: tasks requiring action and recent academic outcomes. It is an accessible Bootstrap collapse region, so guardians can close it after checking the open-item count and reopen it when needed. Empty states are compact and informative, and the previous inactive `View All` link was removed.

School learning and Online Academy subscriptions now use consistent course cards. Each active card exposes the course, teacher or subscription end date, lesson progress, final grade state, recent activity, and an explicit review action. Native progress elements improve semantic accessibility and avoid layout shifts across screen sizes.

Earlier enrolments remain visible in a separate Course History section. Published internal courses from a prior term remain reviewable in guardian read-only mode; expired Online Academy subscriptions remain visible with their recorded progress and grade, but have no course link because their access has ended. Dashboard classification calls `CourseEnrollment.is_active()` explicitly rather than testing the method object.

Guardian course review uses an authorized linked student selected by `student_id`. It no longer dereferences a guardian as a student profile, and it remains read-only: only a student can enter lessons or mark progress.

## Result and Finance Policy

Assignment, assessment, and exam feedback pages share one responsive question-review layout. They retain the existing submission ownership rule: the submitting student or their linked guardian may view them. This is not a change to fee policy.

Term and session report access remains financially constrained in `core/guardian/views.py`. The existing rule allows a report only with a waiver, full payment, or at least 80% of the assigned fee paid. Individual task-feedback pages have always used submission ownership rather than this report-level finance rule.

## Validation

Completed on 15 November 2026:

```powershell
.\lsa_env\Scripts\python.exe manage.py test core.tests.test_guardian --keepdb
.\lsa_env\Scripts\python.exe manage.py test core.tests.test_question_persistence.TaskReviewFlowTests --keepdb
.\lsa_env\Scripts\python.exe manage.py test lsalms.tests.LMSCoreWorkflowTests.test_guardian_can_review_an_enrolled_ward_course --keepdb
.\lsa_env\Scripts\python.exe manage.py check
git diff --check
```

Results:

- `core.tests.test_guardian`: 16 tests passed.
- `TaskReviewFlowTests`: 4 tests passed.
- Guardian LMS course-review regression: passed.
- Django system check: no issues.
- Whitespace check: passed.
- Editor diagnostics: clean for Python and the main dashboard templates. The finance partial has a CSS-language false positive because its inline style contains Django template expressions; Django rendering is covered by the passing suite.
- Local browser server: `http://127.0.0.1:8000/` served successfully. A mobile viewport smoke check found no horizontal overflow on the available public page.

The local development database did not provide an authenticated guardian account for an interactive dashboard screenshot. No account or production-like data was created merely for visual verification. The guardian test suite renders the authenticated dashboard with two wards, tasks, alerts, financial records, published reports, notifications, and messages.

## Primary Files

- `core/auth/views.py`
- `core/templates/guardian/guardian_dashboard.html`
- `core/templates/guardian/partials/_academic_alerts.html`
- `core/templates/guardian/partials/_overview_pane.html`
- `core/templates/guardian/partials/_finance_pane.html`
- `core/templates/guardian/partials/_communication_pane.html`
- `core/templates/guardian/partials/_lms_progress_pane.html`
- `core/templates/base.html`
- `core/static/css/custom.css`
- `core/static/js/script.js`
- `core/tests/test_guardian.py`