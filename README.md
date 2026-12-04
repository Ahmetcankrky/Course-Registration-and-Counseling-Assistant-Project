# Smart Course Registration and Advising Assistant (SWE307 — Topic #5)

A full-stack Python web application built with **Django**, **Django REST Framework**, and responsive **HTML / CSS / JavaScript** supporting university course enrollment and academic advising across two user roles (**Student** and **Advisor**).

## Core Features (7 Modules)

1. **Student Login / Register (`F1`)** — Role-based session authentication, salted password hashing, CSRF protection, and KVKK-compliant student self-registration (Law No. 6698).
2. **Course Listing (`F2`)** — Active term catalog with code/title search, weekday/AKTS/availability filters, prerequisite satisfaction badges, and course detail modal.
3. **Course Registration (`F3`)** — Draft enrollment cart, single-pending-request enforcement (`BR-13`), academic window checks (`BR-05`), enrolled course drop requests (`BR-14`), and request status history.
4. **Prerequisite Check (`F4`)** — Automated validation of direct prerequisites against the student's latest transcript attempt (`BR-07`, `BR-08`) on add-to-cart and submission.
5. **Timetable Conflict Detection (`F5`)** — Real-time weekly overlap checks across cart-vs-cart (`BR-09`) and cart-vs-enrolled (`BR-10`) sections with visual clash highlighting on a 24-hour weekly grid.
6. **Graduation Progress (`F6` — Student Only)** — Private degree audit showing Core/Elective completed vs. required AKTS (240 AKTS total), remaining AKTS, capped completion percentage, and AKTS-weighted CGPA (`BR-18`–`BR-20`).
7. **Advisor Approval (`F7` — Advisor Only)** — Oldest-first pending queue scoped strictly to assigned advisees (`BR-15`), read-only student transcript inspection (`UC-10`), mandatory rejection feedback note (`BR-16`), atomic seat re-check on approval (`BR-11`), and immutable approval logs (`NFR-11`).

## Repository Layout

- `SWE307_Backend/SWE307_Backend/config/` — Django project settings and root URL routing (`/api/` and `/`).
- `SWE307_Backend/SWE307_Backend/core/` — Relational ORM models (14 tables), migrations, `seed_data` command, authentication/catalog views, business-rule services (`academic.py`, `calendar.py`, `registration.py`), workflow API endpoints, and backend tests.
- `SWE307_Backend/SWE307_Backend/frontend/` — Student & Advisor web interfaces (WBS 4.3): Django HTML views with role-based HTTP 403 guards, CSS design tokens (`tokens.css`) and responsive layout (`style.css`), modular JS API/UI controllers (`utils.js`, `api.js`, `auth.js`, `student.js`, `advisor.js`), and frontend integration tests.
- `WBS-4.2.md` — Detailed backend workflow API contract, concurrency guarantees, and Docker + MySQL runbook.

## Quick Local Run (Virtual Environment)

### Option A: Quick Local Demo (SQLite Fallback — No MySQL Setup Required)

From the repository root:

```powershell
cd SWE307_Backend/SWE307_Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install Django==5.2.19 djangorestframework==3.18.3 python-dotenv==1.2.4 pytest

$env:SECRET_KEY = "replace-with-local-dev-secret-key"
$env:DEBUG = "true"
$env:USE_SQLITE = "true"
$env:ACADEMIC_CALENDAR_FILE = "core/academic_calendar.demo.json"

python manage.py migrate
python manage.py seed_data
python manage.py runserver 127.0.0.1:8000
```

Open `http://127.0.0.1:8000/` in your browser.

### Option B: MySQL (Default / Production-Aligned Setup)

Leave `USE_SQLITE` unset (default `False`) and provide `SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `ACADEMIC_CALENDAR_FILE` (or follow the Docker + MySQL 8.4 runbook in [WBS-4.2.md](WBS-4.2.md)).

## Synthetic Demo Accounts (Seeded by `seed_data`)

| Role | Name | E-mail | Password | Notes |
| --- | --- | --- | --- | --- |
| Student | Example Student 1 (`2409011001`) | `student1@istinye.edu.tr` | `DemoStudent2026!` | 144 / 240 AKTS transcript, missing `SWE201` prerequisite for `SWE305` |
| Student | Example Student 2 (`2409011002`) | `student2@istinye.edu.tr` | `DemoStudent2026!` | Empty transcript (`0.0%`, CGPA `–`) |
| Advisor | Dr. Selim Arslan | `selim.arslan@istinye.edu.tr` | `DemoAdvisor2026!` | Assigned advisor for both demo students & new self-registrations |

## Running Automated Tests

```powershell
python -m pytest -p no:cacheprovider tests
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test core frontend --noinput
```
