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

Edit `.env` and replace `CCIRS_SECRET_KEY` with a secret value. The `.env` file is ignored by Git and must not contain real credentials in version control.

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

If you serve the frontend separately with VS Code Live Server, keep the backend running on port 8000. Localhost and 127.0.0.1 frontend origins are supported.

To access from another device, use `http://<server-ip>:8000/` and include that origin in `CCIRS_CORS_ORIGINS` if frontend and API use separate origins.

## Tests

```powershell
cd Backend
uv run pytest
```

## Database

SQLite is stored at `Backend/ccirs.db`. Tables are created automatically at startup. Existing database data is preserved.

## Backend structure

```text
Backend/
|-- app/
|   |-- core/
|   |   |-- __init__.py
|   |   |-- auth.py
|   |   |-- config.py
|   |   `-- security.py
|   |-- __init__.py
|   |-- database.py
|   |-- main.py
|   `-- schemas.py
|-- data/
|   |-- cleaned_complaints.csv
|   `-- complaints.csv
|-- tests/
|   |-- test_auth.py
|   |-- test_main.py
|   |-- test_schema.py
|   `-- test_security.py
|-- clean_data.py
|-- create_admin.py
|-- inspect_data.py
|-- prepare_data.py
|-- visualize_data.py
|-- .env.example
|-- .gitignore
|-- pyproject.toml
|-- requirements.txt
`-- uv.lock
```

### Core files

- `app/core/__init__.py` marks `core` as a Python package for shared application-level utilities.
- `app/core/config.py` loads `.env` values and provides the JWT secret, token lifetime, signing algorithm, and allowed CORS origins.
- `app/core/auth.py` creates and validates JWT access tokens using the shared settings.
- `app/core/security.py` hashes passwords and verifies submitted passwords.

### Application files

- `app/__init__.py` marks the main application directory as a Python package.
- `app/main.py` creates the FastAPI application, configures CORS and startup, and defines health, authentication, and complaint API endpoints. It also serves the `Frontend/` directory when available.
- `app/database.py` creates and accesses the SQLite tables for users, departments, categories, and complaints.
- `app/schemas.py` defines and validates the data accepted by API endpoints with Pydantic.
- `create_admin.py` interactively creates an administrator account and stores only its password hash.

### Supporting files

- `tests/test_main.py` checks the health endpoint, CORS, registration/login, complaint access, and administrator updates.
- `tests/test_auth.py` and `tests/test_security.py` are small manual examples for token and password helper use.
- `tests/test_schema.py` demonstrates valid and invalid complaint input validation.
- `clean_data.py` removes blank/duplicate complaint rows and writes `data/cleaned_complaints.csv`.
- `inspect_data.py` prints a quick summary of the raw complaint dataset.
- `prepare_data.py` splits the cleaned data into training and testing sets for model work.
- `visualize_data.py` plots complaint counts by category.
- `data/complaints.csv` is the input complaint dataset; `data/cleaned_complaints.csv` is its cleaned output.
- `.env.example` lists supported local environment variables; copy it to `.env` and set a private JWT secret.
- `.gitignore` excludes local secrets, generated database files, and Python/build artifacts from Git.
- `pyproject.toml` defines package metadata, runtime dependencies, and development dependencies for `uv`.
- `requirements.txt` lists Python packages for pip-based setup.
- `uv.lock` pins the resolved dependency versions used by `uv sync`.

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
