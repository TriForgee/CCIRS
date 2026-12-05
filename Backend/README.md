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
  "category": "IT_Network",
  "description": "Campus Wi-Fi is not working in the library."
}
```

The JSON file must contain a valid `category` and a 10-to-500-character `description`, matching the API request contract.

To access from another device, use `http://<server-ip>:8000/` and include that origin in `CCIRS_CORS_ORIGINS` if frontend and API use separate origins.

## Tests

```powershell
cd Backend
uv run pytest
```

## Complaint category suggestion (Days 9–10)

Open `notebooks/04_tuned_classifier.ipynb` in VS Code or Jupyter and run all cells to tune the TF-IDF + Logistic Regression pipeline, inspect held-out accuracy and per-category F1, scan common personal-data patterns, and write `artifacts/complaint_classifier.joblib`. On the current 400-row dataset, the recorded held-out accuracy is 0.8875 and macro F1 is 0.8878. Re-run the notebook after changing the data or model; the new output is authoritative. A team member should review the data and privacy scan before relying on privacy approval.

FastAPI loads this trusted model file during startup. If the artifact is missing, the API intentionally fails to start rather than silently returning unusable predictions. The authenticated `POST /predict-category` endpoint accepts `{"description": "..."}` and returns `suggested_category`, `confidence`, and `advisory_only: true`. It does not create or change a complaint. The student can choose whether to apply the suggestion; complaint submission still sends the selected category through `POST /complaints`.

`notebooks/03_baseline_classifier.ipynb` documents the Day 8 baseline for comparison.

## Database

SQLite is stored at `Backend/ccirs.db`. Tables are created automatically at startup. Existing database data is preserved.

## Admin registration codes

The registration form sends the code as `admin_code`. The backend accepts that field and also accepts `organization_code` for existing API clients. The code is checked against a single-use hashed entry in SQLite.

From the `Backend` directory, provision a registration code in the SQLite database:

```powershell
uv run python create_organization_code.py
```

The command prints a randomly generated code once. Share it with the intended tester through a private channel; do not commit it. The database stores only its hash, and each code is consumed atomically after one successful admin registration. A failed registration does not consume the code. Run the command against the same backend database the frontend is using.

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
