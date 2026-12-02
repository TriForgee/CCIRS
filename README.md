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
`js/app.js` provides shared form validation, password controls, character counters, sample
dashboard filters, and page-level interactions. To run the application with its API, start the
backend from the `Backend/` directory:

```powershell
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then open `http://localhost:8000/`. The API docs are available at `http://localhost:8000/docs`.
If you only want to preview the static frontend, you can open `Frontend/index.html` directly or
serve the `Frontend/` directory separately; forms that use the API still require the backend.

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

Set `CCIRS_SECRET_KEY` and, if admin registration is needed,
`CCIRS_ADMIN_CODE` in `Backend/.env`. The `.env` file is ignored by Git
and must only contain local secrets.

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
