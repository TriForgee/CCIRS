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

Edit `.env` and replace the `CCIRS_SECRET_KEY` placeholder with a long, unique
secret. The centralized security configuration fails fast if the key is missing.
The `.env` file is ignored by Git and must not be committed or shared publicly.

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

### AI support chatbot

Authenticated students and admins can use the read-only `POST /chat` endpoint.
Students' recent complaint summaries, or admins' aggregate complaint statistics,
are sent to Groq to generate replies. Do not include sensitive information in
chat messages. The chatbot does not create, edit, assign, or delete complaints.

Set `GROQ_API_KEY` in the local environment or hosting provider's secret settings.
`CCIRS_CHAT_MODEL` and `CCIRS_CHAT_TIMEOUT_SECONDS` are optional; the defaults are
shown in `.env.example`. The default model is `openai/gpt-oss-20b`, listed for the
Groq Developer plan in the [supported models](https://console.groq.com/docs/models).
The endpoint returns `503` until an API key is configured,
and is limited by the existing per-IP authentication rate limiter. `httpx` is
already included in the backend dependencies.

The floating widget is included on the student dashboard, new-complaint page, and
admin dashboard. It uses the same browser token and deployed API base URL as the
main frontend. Admin aggregate context is scoped to the signed-in administrator's
department. Add the configured API key to both local development
and production environments as needed; never commit the key.

## Days 11–12: PostgreSQL, deployment, and sign-off

The API keeps the same routes and data helpers while selecting its database from `DATABASE_URL`. Leave `DATABASE_URL` blank for local SQLite; `CCIRS_DATABASE_URL=sqlite:///ccirs.db` remains supported for existing local setups. Set `DATABASE_URL` to a PostgreSQL URL for hosting. PostgreSQL requests use a bounded connection pool (`CCIRS_DB_POOL_SIZE`, default 50); configure it to stay within the database provider's connection limit. In production, startup refuses to run unless `CCIRS_ENV=production`, `CCIRS_SECRET_KEY` is a unique secret of at least 32 characters, and `DATABASE_URL` points to PostgreSQL.

### Back up and migrate existing SQLite data

Before copying an existing SQLite database, create a backup and verify that it opens cleanly. Keep that backup until the team checks the migrated data. Do not run the migration against a PostgreSQL database that already has users, organization codes, or complaints; the script deliberately refuses that condition.

From the `Backend` directory, first back up the SQLite source and confirm SQLite reports `ok`:

```powershell
Copy-Item .\ccirs.db .\ccirs-before-migration.db
uv run python -c "import sqlite3; db=sqlite3.connect('ccirs-before-migration.db'); print(db.execute('PRAGMA integrity_check').fetchone()[0]); db.close()"
```

Then set `DATABASE_URL` to the new PostgreSQL database and run:

```powershell
uv run python scripts/migrate_sqlite_to_postgres.py `
  --source .\ccirs.db `
  --backup-file .\ccirs-before-migration.db
```

The migration checks SQLite integrity and foreign keys, verifies that the backup contains the same rows as the source, copies IDs and complaint data, maps department IDs, and resets PostgreSQL ID sequences. After migration, export a PostgreSQL backup with `pg_dump --format=custom --no-owner --file=ccirs-post-migration.dump "$env:DATABASE_URL"` and restore it to a disposable database to verify the PostgreSQL backup process.

For the live database, enable the hosting provider's scheduled backups and retention policy. Periodically restore one backup to a disposable database and run the smoke checks before relying on it.

### Build and deploy the API container

The container serves the API and model; deploy the frontend separately and set its exact origin in `CCIRS_CORS_ORIGINS`.

From the repository root:

```powershell
docker build -f Backend/Dockerfile -t ccirs-backend .
```

Configure `CCIRS_ENV=production`, `CCIRS_SECRET_KEY`, `DATABASE_URL`, and `CCIRS_CORS_ORIGINS` in the hosting provider's secret/environment settings. Do not put production secrets in Git or in the image. Expose port `8000`, configure the host health check to call `/health`, and ensure the host can reach the managed PostgreSQL service. Enable the provider's HTTPS endpoint and use the public HTTPS URL for the browser app. The API loads the `.joblib` artifact from the image at startup.

### Deploy the backend on Vercel

Vercel runs this FastAPI application as a Python Function; it does not use `Backend/Dockerfile`. Create a Vercel project from this repository and set its **Root Directory** to `Backend`. Vercel detects Python 3.12 from `pyproject.toml` and the FastAPI app at `app/main.py`. `vercel.json` explicitly includes the trained classifier file required during startup.

Create a PostgreSQL database through a Vercel Marketplace provider such as Neon, then connect it to the project. Use its pooled PostgreSQL connection string for `DATABASE_URL`, and set these Production environment variables in Vercel:

- `CCIRS_ENV=production`
- `CCIRS_SECRET_KEY` to a unique random value of at least 32 characters (generate locally with `uv run python -c "import secrets; print(secrets.token_urlsafe(48))"`; enter it directly in Vercel and do not commit it)
- `DATABASE_URL` to the provider's pooled PostgreSQL URL
- `CCIRS_DB_POOL_SIZE=1` to keep each serverless instance's connection pool small
- `CCIRS_CORS_ORIGINS` to the exact deployed frontend origin, with no trailing slash

If existing SQLite users or complaints should be retained, back up and migrate `ccirs.db` to the empty PostgreSQL database before relying on the deployment; use the migration steps above. If no existing records need to be retained, the API creates empty tables on startup. After deployment, check `https://<deployment-domain>/health`, `/docs`, and the authenticated `/predict-category` endpoint, then run the smoke and load checks above.

Vercel Hobby is free for personal, non-commercial projects. Its Git integration does not support private repositories owned by a GitHub organization; for this repository, deploy manually from each local project directory with the Vercel CLI, or use an account/plan that can connect the organization repository. **A Git push alone does not deploy changes under this manual CLI setup.** The CLI still requires an authorized Vercel account login. See Vercel's [Git deployment limits](https://vercel.com/docs/git) and [CLI deployment guide](https://vercel.com/docs/projects/deploy-from-cli).

### Manual Vercel deployment (`Backend` and `Frontend`)

1. Ensure `.vercelignore` files remain in place (`Backend/.vercelignore` and `Frontend/.vercelignore`) so `.env*`, `.vercel/`, and local dev files are excluded from uploads.
2. Deploy the backend from `CCIRS/Backend`:
   ```powershell
   cd Backend
   vercel --prod
   ```
3. Deploy the frontend from `CCIRS/Frontend`:
   ```powershell
   cd Frontend
   vercel --prod
   ```
4. In the Vercel dashboard for `ccirs-frontend`, ensure **Deployment Protection / Vercel Authentication** is disabled for production so students and admins can open the site publicly without a Vercel login. Keep `ccirs-backend` JWT authentication enabled (removing Vercel protection does not bypass CCIRS login).
5. **Production data decision:** The Neon PostgreSQL production database starts fresh with empty tables; local `ccirs.db` records are not automatically copied unless you explicitly run `scripts/migrate_sqlite_to_postgres.py`. Remember to provision admin registration codes against the **production** `DATABASE_URL` (not local SQLite) when registering production admins.

### Authentication rate limiting and browser token notes

- `/auth/login`, `/auth/register`, and `/auth/admin/register` enforce a per-IP sliding-window rate limit (`CCIRS_AUTH_RATE_LIMIT_MAX=10`, `CCIRS_AUTH_RATE_LIMIT_WINDOW_SECONDS=60` by default). On Vercel serverless functions, this in-memory limiter applies per warm function instance; for multi-instance enforcement at scale, add edge/Redis rate limiting.
- Both `Backend` and `Frontend` (`Frontend/vercel.json`) set `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- The frontend stores JWT bearer tokens in `localStorage`. All user-supplied values rendered into DOM tables are escaped via `escapeHtml` or `textContent`; migrating to `HttpOnly` cookies can further reduce token exposure if an XSS bug is ever introduced.

### Live smoke test and release checklist

Set a dedicated test student's credentials as environment variables; the smoke script does not create, edit, or delete complaints:

```powershell
$env:CCIRS_BASE_URL = "https://your-api-host"
$env:CCIRS_SMOKE_STUDENT_EMAIL = "smoke-test-student@example.org"
$env:CCIRS_SMOKE_STUDENT_PASSWORD = "use-a-secret-from-your-host"
uv run python scripts/smoke_test.py
```

To check the SRS ordinary-API target, run the non-mutating list-endpoint load check against the deployed API:

```powershell
uv run python scripts/load_test.py
```

The SRS nine-item MVP checklist is covered by the API and test suite: secure registration/login; persisted complaint submission; student-only complaint listing; admin complaint listing; admin status updates; hashed-password checks; IDOR protection; student denial from admin endpoints; and passing backend Pytest tests. Before the Day 12 demo, the team should also confirm `/health` and authenticated prediction work on the deployed host; prediction leaves complaints unchanged and meets the three-second target; Arwa reviews the dataset/model privacy and security; Musfira verifies the form uses the suggestion while keeping the student's category choice; and a database backup has been restored successfully to a disposable database. A real cloud deployment and these human sign-offs require the team's hosting account, PostgreSQL credentials, and participation.

## Database

With no `DATABASE_URL`, SQLite is stored at `Backend/ccirs.db`. Tables are created automatically at startup. Existing database data is preserved. With a PostgreSQL URL, the same tables and API operations are created/used in PostgreSQL.

## Admin registration codes

The registration form sends the code as `admin_code`. The backend accepts that field and also accepts `organization_code` for existing API clients. The code is checked against a single-use hashed entry in SQLite.

From the `Backend` directory, provision a registration code in the SQLite database:

```powershell
uv run python scripts/create_organization_code.py
```

The command prints a randomly generated code once. Share it with the intended tester through a private channel; do not commit it. The database stores only its hash, and each code is consumed atomically after one successful admin registration. A failed registration does not consume the code. Run the command against the same backend database the frontend is using.

The admin registration form uses `/meta` for the shared category and department
lists and to determine whether an Overall Admin already exists. The first
registration may select “All departments (Overall Admin)”; later registrations
must choose one department. A database uniqueness guard also prevents a second
Overall Admin. The Overall Admin can see and route every complaint, including
unassigned complaints. Department Admin complaint lists, statistics, and chatbot
aggregates are scoped to their assigned department. The API checks these scopes on
every complaint read and update; department admins can update status only for
complaints assigned to them.

`POST /auth/signout` deactivates the signed-in account without deleting its
complaints. Re-registration with the same account identity restores that user
record; ordinary log out only clears the browser session.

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
- Database: SQLite for local development; PostgreSQL for deployment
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
