# Ciproo QA Automation Platform

Professional QA automation ecosystem with separate User Bot and Admin Panel, secure RBAC auth, real test execution, scheduling, bug reporting, and audit logs.

## Platform Modules

- User App: `ciproo_bot.py`
- Admin App: `admin_panel.py`
- Security/RBAC service: `backend/security_v10.py`
- Execution orchestration: `backend/execution_engine.py`
- Ops storage (logs/schedules/bugs): `backend/platform_store.py`
- Selenium executor: `backend/executor_v5.py`
- Selenium test generator: `backend/test_generator_v5.py`

## Quick Start (Windows PowerShell)

```powershell
cd "C:\Users\ADMIN\Downloads\SeleniumBase-master\SeleniumBase-master\automation_bot"
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open: `http://localhost:8501`

## Run Admin Panel (Separate)

```powershell
python -m streamlit run admin_panel.py --server.port 8502
```

## Run User Bot Directly

```powershell
python -m streamlit run ciproo_bot.py --server.port 8501
```

## Run Background Scheduler Worker

```powershell
python scheduler_worker.py
```

The worker checks due schedules and executes them automatically.

## User Bot Sections

- Dashboard
- Test Creation
- Test Execution
- Automation Tools
- Reports
- Bug Reports
- Scheduling
- Settings

## Admin Panel Sections

- Dashboard
- User Management
- License Management
- System Monitoring
- Logs
- Settings

## Expected Input Columns

- `Test_Case_ID`
- `Description`
- `Steps`
- `Expected_Result`

Also supported aliases:

- `Test Case ID` -> `Test_Case_ID`
- `Expected Result` -> `Expected_Result`

## Core Features

- Secure login with role separation (`admin` vs `user`)
- Full user lifecycle controls (approve, block, unblock, delete, role update)
- License control (hourly, daily, monthly, custom expiration)
- Real execution attempts for Selenium/Playwright/Cypress
- Cross-browser runs, API tests, load tests
- Automatic bug report creation on failures
- Schedule creation and due-run processing
- Searchable immutable audit events
- Export reports in HTML, Excel, and PDF

## Default Admin Bootstrap

- Email: `aneesch435@gmail.com`
- Password: `Anees@321@Admin??`

For production, override with environment variables:

- `CIPROO_ADMIN_EMAIL`
- `CIPROO_ADMIN_PASSWORD`
- `CIPROO_JWT_SECRET`
- `POSTGRES_URL`
- `REDIS_URL`
- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USER`
- `SMTP_PASSWORD`
- `SMTP_FROM`
