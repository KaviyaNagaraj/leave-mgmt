# Employee Leave Management API

Full-stack leave management app: Django REST Framework + PostgreSQL backend with a web UI. JWT auth, role-based access (Employee / Manager / HR), approval workflow, audit log, Swagger docs, 99% test coverage, Docker, GitHub Actions CI/CD.

**Web app:** [https://leave-mgmt-ue1r.onrender.com/app/](https://leave-mgmt-ue1r.onrender.com/app/)

**API docs (Swagger):** [https://leave-mgmt-ue1r.onrender.com/api/docs/](https://leave-mgmt-ue1r.onrender.com/api/docs/)

> Demo login (password `Pass@1234`): `hr`, `manager`, `employee1`, `employee2`. The app runs on Render's free plan, so the first request after idle time can take 30-60 seconds.
## Roles & permissions

| Action | Employee | Manager | HR |
|---|---|---|---|
| Apply / view own leave | yes | yes | yes |
| Cancel own pending leave | yes | yes | yes |
| View team leaves | no | own team | all |
| Approve / reject | no | own team only (not own leave) | anyone (not own leave) |
| Manage users, departments, leave types, balances | no | no | yes |
| View audit log | no | no | yes |

## Run with Docker (easiest)

```bash
docker compose up --build
```
Open http://localhost:8000/api/docs/ . Demo users (password `Pass@1234`): `hr`, `manager`, `employee1`, `employee2`.

## Run locally

```bash
python -m venv venv && venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
# PostgreSQL: create DB `leave_db`, or set DATABASE_URL (sqlite:///db.sqlite3 also works)
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Tests

```bash
pytest          # fails if coverage < 80%
flake8 .
```

## Key endpoints

`POST /api/auth/login/` · `GET /api/users/me/` · `POST /api/leaves/` · `GET /api/leaves/?status=PENDING`
· `POST /api/leaves/{id}/approve|reject|cancel/` · `/api/leave-types/` · `/api/leave-balances/`
· `/api/users/` (HR) · `/api/audit-logs/?action=&model=&user=&date_from=&date_to=` (HR)

## Business rules

Date range valid, no overlap with pending/approved leave, enough balance (auto-created from the
yearly quota), balance deducted on approval, only pending leave can be decided/cancelled,
nobody approves their own leave. Every create/update/delete/approve/reject/cancel is written to
`AuditLog` with user, IP and changes (passwords never logged).

## Deploy (Render)

1. Push to GitHub. 2. Render → New → Blueprint → pick repo (uses `render.yaml`).
3. Render service → Settings → Deploy Hook → copy URL → GitHub repo Secrets → `RENDER_DEPLOY_HOOK`.


## Screenshots

**Login** (demo users are one click away)

![Login](docs/screenshots/01-login.png)

**Employee: balance, apply for leave, my requests**

![Employee](docs/screenshots/02-employee-apply.png)

**Manager: approve or reject team requests**

![Manager team requests](docs/screenshots/03-manager-team.png)
![Manager approved](docs/screenshots/04-manager-approved.png)

**HR: audit log of every action**

![HR audit log](docs/screenshots/05-hr-audit.png)

**API documentation (Swagger)**

![Swagger](docs/screenshots/06-swagger.png)

**CI/CD: all jobs green**

![CI](docs/screenshots/07-ci-green.png)

## Features added in v2

- **Working-day calculation**: weekends and public holidays are not deducted from leave balance; live preview while applying.
- **Team calendar**: month view of who is on leave, with public holidays.
- **Conflict warning**: warns employees and managers when teammates are already on leave.
- **HR analytics**: KPIs and charts by month, leave type and department, plus CSV export (audit-logged).
- **Holiday management** for HR.