# CCIRS
Campus complaint and issue reporting system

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
- Complaint submission
- Complaint tracking
- Admin dashboard
- Overall and department-scoped admin dashboards
- Complaint assignment and status management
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

## Frontend Structure

```text
Frontend/
|-- index.html
|-- html/
|   |-- login.html
|   |-- register.html
|   |-- admin-login.html
|   |-- student-dashboard.html
|   |-- complaint.html
|   `-- admin-dashboard.html
|-- css/
|   `-- style.css
|-- js/
|   |-- script.js
|   `-- app.js
`-- .vscode/
```

The HTML pages share `css/style.css` for the design system and `js/script.js` for navigation.
`js/app.js` provides shared form validation, password controls, character counters, API-backed
dashboard interactions, and page-level interactions.

Admin registration and dashboard behavior uses the backend's shared `/meta` lists. One Overall
Admin can route unassigned complaints to departments; Department Admins only see and update
complaints assigned to their own department.

## Run the application

The backend serves the frontend as well as the API. Start it from the `Backend/` directory and
leave that terminal open:

```powershell
cd Backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

For reload mode, exclude SQLite files so database writes do not restart the server:

```powershell
cd Backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-exclude "*.db*" --reload-exclude "*.sqlite3"
```

Then open `http://localhost:8000/`. This link works only while the backend terminal is running.
The API docs are available at `http://localhost:8000/docs`.

To use VS Code Live Server instead, keep the backend running, then open `Frontend/index.html` with
**Go Live**. The local frontend origins on ports `5500` and `5501` are allowed by the backend CORS
configuration. If Live Server uses another port, add its exact origin to `CCIRS_CORS_ORIGINS` in
`Backend/.env` and restart the backend. Opening an HTML file directly with `file://` is not
supported for API requests; use Live Server or the backend-served `http://localhost:8000/` page.

## Setup and run

Prerequisites:

- Windows, Linux, or macOS
- Python 3.11 through 3.13
- `uv`

Install `uv` on Windows:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
```

From the project root:

```powershell
cd CCIRS\Backend
uv sync
Copy-Item .env.example .env
```

Set `CCIRS_SECRET_KEY` in `Backend/.env`. Admin registration uses a hashed,
single-use organization code; provision one from the `Backend/` directory with
`uv run python scripts/create_organization_code.py`. The `.env` file is ignored
by Git and must only contain local secrets.

Start the complete application:

```powershell
cd CCIRS\Backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

URLs:

- Frontend: http://localhost:8000/
- Health: http://localhost:8000/health
- API docs: http://localhost:8000/docs

Run tests:

```powershell
cd CCIRS\Backend
uv run pytest -q
```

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
