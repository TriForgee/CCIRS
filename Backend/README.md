# CCIRS
Campus complaint and issue reporting system

## Prerequisites

- Windows, Linux, or macOS
- Python 3.11-3.13
- `uv` package manager

Install uv:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

If `uv` is still not recognized in an already-open PowerShell or VS Code terminal,
refresh that terminal's PATH (or close and reopen the terminal):

```powershell
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
uv --version
```

## Setup

From the `Backend` directory:

```powershell
uv sync
Copy-Item .env.example .env
```

Edit `.env` and set a secret `CCIRS_SECRET_KEY`. The `.env` file is ignored by Git and must not be committed or shared publicly.

## Run

The FastAPI application serves both the API and the HTML frontend:

```powershell
cd Backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open:

- Frontend: http://localhost:8000/
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

## Validate complaint JSON

The API schema can also validate a sample JSON payload from the command line:

```powershell
uv run python validate_complaint.py complaint.json
```

Example `complaint.json`:

```json
{
  "category": "Internet & Wi-Fi",
  "description": "Campus Wi-Fi is not working in the library."
}
```

The JSON file must contain a valid `category` and a 10-to-500-character `description`, matching the API request contract.

The local VS Code Live Server origins `http://localhost:5500`, `http://127.0.0.1:5500`,
`http://localhost:5501`, and `http://127.0.0.1:5501` are included in the example CORS setting.
If Live Server uses another port, add its exact origin to `CCIRS_CORS_ORIGINS` in `.env` and
restart the backend. To access from another device, use `http://<server-ip>:8000/` and include
that origin in `CCIRS_CORS_ORIGINS` if frontend and API use separate origins.

## Tests

```powershell
cd Backend
uv run pytest
```

## Day 8 baseline classifier

Open `notebooks/03_baseline_classifier.ipynb` in VS Code or Jupyter and run all cells. It uses the cleaned complaint dataset and a fixed stratified 80/20 split. The initial baseline reached 0.8875 accuracy and 0.8879 macro F1 on 80 held-out examples. Re-run the notebook after changing the data or code; its new output is the current result. This notebook does not save a model artifact or connect predictions to the API; that is a later roadmap task.

## Database

SQLite is stored at `Backend/ccirs.db`. Tables are created automatically at startup. Existing
complaints are preserved during the category and department migration; old category names are
mapped to the new list, and the retired `Student Affairs` department maps to `Administration`.
Legacy admins without a department are migrated as `Administration` Department Admins rather
than receiving broader Overall Admin access.

## Admin registration codes

The registration form sends the code as `admin_code`. The backend accepts that field and also accepts `organization_code` for existing API clients. The code is checked against a single-use hashed entry in SQLite.

From the `Backend` directory, provision a registration code in the SQLite database:

```powershell
uv run python create_organization_code.py
```

The command prints a randomly generated code once. Share it with the intended tester through a private channel; do not commit it. The database stores only its hash, and each code is consumed atomically after one successful admin registration. A failed registration does not consume the code. Run the command against the same backend database the frontend is using.

## Logout and account sign out

Logging out only clears the browser session. `POST /auth/signout` deactivates the authenticated account without deleting its user record or complaints; inactive accounts cannot log in or use authenticated endpoints. Students can re-register with the same email and profile details to restore their account and complaint history. Admins must re-register with the same email, admin type, and department, using a fresh organization code, to restore their previous role and scope.

## Admin roles and complaint routing

The admin registration department list includes `All departments (Overall Admin)` only while
there is no Overall Admin. The first successful registration with department value `All` creates
the single Overall Admin; all other admins are assigned to one department. SQLite enforces the
single Overall Admin constraint with a unique partial index, in addition to the API check.

`GET /meta` provides the shared category and department lists, category-to-department suggestions,
and the `overall_admin_exists` flag used by the registration form. Newly submitted complaints
remain unassigned until the Overall Admin assigns one.

`GET /complaints` and `GET /admin/complaints` return all complaints to the Overall Admin and only
assigned complaints from the admin's own department to a Department Admin. `GET /admin/stats`
uses the same scope. On `PATCH /complaints/{id}`, only the Overall Admin may set or clear
`department`; either the Overall Admin or the owning Department Admin may update status.
Department dashboards refresh their complaint list and totals every 15 seconds.

## Project Description

CCIRS (Campus Complaint & Issue Reporting System) is a web-based system designed to help students report campus-related complaints and issues and allow authorized administrators to manage and track those complaints.

The system aims to provide a simple, organized, and secure way to submit, track, and manage campus complaints.

## Objectives

- Provide students with an easy way to submit complaints.
- Allow students to track their submitted complaints.
- Allow administrators to view and manage complaints.
- Maintain secure user authentication and authorization.
- Protect users' data and prevent unauthorized access.

## Main Features

- Student registration and login
- Complaint submission and student-owned complaint editing/deletion
- Admin registration protected by an organization code
- Complaint tracking
- Admin dashboard
- Complaint status management
- Role-based access control
- Secure authentication
- Security testing and vulnerability assessment
- AI-based complaint classification

## Technology Stack

- Frontend: HTML, CSS, JavaScript
- Backend: Python / FastAPI
- Database: SQLite
- AI/ML: Python-based model
- Version Control: Git & GitHub

## Team Members

| Talha Shoaib   | AI Engineering |
| Musfira Naveed | Full-Stack Development |
| Arwa Shoaib    | Cybersecurity |

## Project Status

 **Currently in Development**

The project is currently under development. Features, security controls, testing, and documentation will be added progressively.

## Security

Security is an important part of CCIRS. The project will include security practices such as:

- Secure password storage
- Input validation
- Protection against SQL Injection and XSS
- Authentication and authorization
- Role-Based Access Control (RBAC)
- IDOR testing and prevention
- OWASP Top 10 security review
- Secure handling of application secrets
- Security testing before deployment
