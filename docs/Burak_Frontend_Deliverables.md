# SWE307 — Frontend Developer Deliverables (WBS 4.3 / Activity H)

**Smart Course Registration and Advising Assistant (Topic #5 — Python Implementation)**

| Field | Value |
| --- | --- |
| **Prepared By** | Burak Yorulmaz (Frontend Developer) — Student ID: `2309011017` · Section `1` |
| **Project Manager** | Ahmet (Group Leader) |
| **Course / Instructor** | SWE307 – Software Systems Analysis and Design · Dr. Alper ÖNER |
| **WBS Package / PERT Activity** | WBS 4.3 (Frontend Views & Interactive Schedule UI) · Activity H |
| **Report Contributions** | Section 5.12 (UI Walkthrough, Integration & Screenshots), Section 5.13 (Role Row), Section 5.14 (AI Usage Rows) |
| **Diagram Produced** | Figure 5.12d — Frontend Component & Page Flow Mapping |

---

## 1. Diagram Produced — Frontend Component & Page Flow Mapping

```mermaid
flowchart TD
    Browser["Student / Advisor Web Browser"] --> Entry["GET / or /login/ (auth.html + auth.js)"]

    Entry -->|POST /api/auth/register/ + CSRF| RegAPI["DRF RegisterView (BR-01, BR-02, NFR-05)"]
    Entry -->|POST /api/auth/login/ + CSRF| LoginAPI["DRF LoginView (DT-2, BR-04)"]

    LoginAPI -->|Role = STUDENT| StudentRoute["GET /student/ (student.html + student.js)"]
    LoginAPI -->|Role = ADVISOR| AdvisorRoute["GET /advisor/ (advisor.html + advisor.js)"]

    StudentRoute -->|Advisor opens /student/| Guard403["HTTP 403 Forbidden (403.html · NFR-03)"]
    AdvisorRoute -->|Student opens /advisor/| Guard403

    subgraph StudentUI ["Student Workspace (Features F2-F6)"]
        S_Cat["Tab 1: Course Catalog & Detail Modal (F2)"]
        S_Cart["Tab 2: Draft Cart, Live Alerts & Weekly Grid (F3, F4, F5)"]
        S_Prog["Tab 3: Private Graduation Progress Audit (F6 · D10)"]
    end

    StudentRoute --> S_Cat
    StudentRoute --> S_Cart
    StudentRoute --> S_Prog

    subgraph AdvisorUI ["Advisor Approval Portal (Feature F7)"]
        A_Queue["Oldest-First Pending Queue (FR-25 · BR-15)"]
        A_Detail["Request Detail & Live Seat Check (FR-26)"]
        A_Trans["Read-Only Transcript Panel (UC-10)"]
        A_Decide["Approve / Reject + Feedback Note (BR-11, BR-16)"]
    end

    AdvisorRoute --> A_Queue
    A_Queue --> A_Detail
    A_Detail --> A_Trans
    A_Detail --> A_Decide

    subgraph SharedJS ["Shared Frontend Layer"]
        ApiClient["api.js (Same-Origin Cookies + X-CSRFToken + NFR-06 Normalizer)"]
        Utils["utils.js (DD.MM.YYYY · 24h Time · AKTS · CGPA Dash · XSS Escape)"]
        Tokens["tokens.css + style.css (Navy #1E3A8A · Responsive <=600px)"]
    end

    StudentUI --> ApiClient
    AdvisorUI --> ApiClient
    ApiClient --> BackendAPI["Django REST API (/api/courses/, /api/validation/*, /api/registrations/, /api/enrollments/, /api/graduation/progress/, /api/advisor/*)"]
```

---

## 2. Contribution to Section 5.12 — Frontend Implementation & Walkthrough

The frontend is built as a dedicated Django app (`SWE307_Backend/SWE307_Backend/frontend/`) served on the same origin as the DRF API (`http://127.0.0.1:8000/`).

- **Session & CSRF Protection (`NFR-04`):** `api.js` fetches the CSRF token via `/api/auth/csrf/` and `/api/frontend/bootstrap/`, sends `X-CSRFToken` on every `POST`, and refreshes the token after login.
- **Role-Based Route Protection (`NFR-03`, `US-03`):** Unauthenticated users visiting `/student/` or `/advisor/` are redirected (`302`) to `/login/`; cross-role browser access returns `HTTP 403 Forbidden` with structured `NFR-03` feedback.
- **Design System & Localization (`NFR-07`, `NFR-12`):** `tokens.css` and `style.css` implement İclal's CSS design tokens (`#1e3a8a`, `#15803d`, `#b91c1c`, `#b45309`), responsive `<=600px` stacking, `.timetable-wrapper` horizontal scrolling, `DD.MM.YYYY` dates, 24-hour times, `AKTS` units, and `–` for null CGPA.
- **Automated Verification:** `pytest tests` (25 passed), `manage.py check` (0 issues), `manage.py makemigrations --check --dry-run` (no changes), and `manage.py test core frontend --noinput` (56 tests run, all non-MySQL-concurrency tests passing).

---

## 3. Section 5.13 — Role and Contribution Matrix Row

| Student Name | Student ID | Sec. | Role(s) | Report Sections Written | Diagrams Produced | Code / Modules Developed | Other Contributions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Burak Yorulmaz | 2309011017 | 1 | Frontend Developer | 5.12 (UI Screenshots & Walkthrough) | Frontend Component / Page Flow mapping (Figure 5.12d) | Student & Advisor web interfaces (`frontend/` Django app: Login/KVKK Register, Course Catalog & Detail Modal, Draft Cart, Weekly Schedule Grid with Clash Highlighting, Graduation Progress Audit, Advisor Approval & Transcript Panel, CSRF/Session API client & integration tests) | Frontend-backend API integration, local demo launcher script, live demo walkthrough |

---

## 4. Section 5.14 — AI Usage Statement Rows

| Report section / part | AI used? | Tool(s) | Purpose of use | Reviewed by (student) |
| --- | --- | --- | --- | --- |
| 5.12 Implementation and Testing (Frontend Walkthrough) | Yes | Antigravity (Gemini) | Drafting Section 5.12 frontend architecture walkthrough, component/page flow diagram, and demo checklist aligned with team specs | Burak Yorulmaz |
| Software – source code (Frontend) | Yes | Antigravity (Gemini) | Scaffolding Django `frontend/` views, HTML templates, responsive CSS, modular JavaScript API/UI controllers, and frontend integration tests | Burak Yorulmaz |
| Software – UI design (CSS / Component Integration) | Yes | Antigravity (Gemini) | Translating UI/UX design tokens (`tokens.css`) and wireframes into responsive timetable grid, progress bars, and structured `NFR-06` alert components | İclal Deryahan, Burak Yorulmaz |
