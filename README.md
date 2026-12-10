<p align="center"><img src="frontend/public/brand/logo-horizontal.svg" alt="HealthWise AI" height="72"></p>

# HealthWise AI

**AI-Powered Hospital Management and Patient Health Report Analysis & History Tracking System**
*AI-Assisted Health Reports, Doctor Review and Patient History Management*

B.Tech Data Science Engineering final-year project.

> HealthWise AI provides AI-assisted educational analysis of uploaded health reports. It is not a diagnostic system.
> AI analysis must be reviewed by a qualified healthcare professional. Prescriptions are created only by authorized doctors.

Brand files (logo, app icons, splash, colours and usage rules): `frontend/public/brand/`.

## 1. What it does

A multi-user hospital system with five roles: **Admin, Doctor, Hospital Employee, Patient, Pharmacy staff**.

```
Employee registers patient -> uploads report -> backend REALLY reads it (PDF text / OCR)
 -> rule engine compares each value with the range printed in the report -> AI explains in simple words
 -> status "Waiting for doctor review" -> Doctor reviews, adds note + recommendation + prescription
 -> Patient sees the reviewed result -> Pharmacy dispenses -> Patient sees dispensing status
```

Rules that run through the whole project:
- **No fake data.** Every upload is processed; failed or non-health files are rejected and never saved. An empty database shows empty states.
- **AI never decides.** Status (above / below / within / unknown) comes from deterministic code using the range in the report. The optional LLM only rewrites explanations, behind a safety filter. The app works without an LLM.
- **Doctor has the final word.** AI text is labelled "AI-generated"; doctor content is labelled "Doctor's Note / Recommendation".
- **Strict role-based access** (see matrix in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)) and an **audit log** of important actions.

### Patient notifications, medicine reminders and files

The notification centre provides role-scoped updates for appointments, reports, prescriptions and other hospital events. Patients can manage notification categories, quiet hours and delivery preferences. External delivery is opt-in and log-only by default; push and email require provider configuration. Messages sent outside the app use generic text to avoid exposing clinical details on a lock screen.

Patients can review proposed medicine schedules, confirm reminder times, and mark doses as taken, snoozed or skipped. The Android app also supports opt-in local medicine reminders that can ring without an internet connection; they use generic notification text. See [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md) for channel setup, privacy details and limitations.

Supported report files can be viewed or downloaded in the app, and report summaries can be exported as PDFs. Access follows the same patient and staff permissions as the report screens.

### Any kind of report, with suggestions for doctors and tips for patients

Uploads are not limited to lab tables. The system also reads **X-ray / CT / MRI / ultrasound reports, ECGs, biopsy reports, discharge
summaries, prescriptions and clinical notes** (PDF, photo with OCR, or text). Documents that are not medical (invoices, letters) are still rejected.

For every saved report the doctor gets:
- **Key statements** from the report, each marked "looks normal" or "worth a look" (negation is understood: "no evidence of mass" is normal).
- **Flagged for prompt attention** when the wording suggests urgency (for example "pulmonary embolism").
- **Suggestions for the doctor**: points to consider (compare with earlier studies, reconcile medicines, follow-up tests ...). Never orders.
- **Draft tips for the patient**, which the doctor can turn into their own official advice with one click ("Use as my advice").

The patient sees **general tips only after the doctor has reviewed the report**, clearly labelled as computer-generated, and never sees the
doctor-only suggestions or flags. Employees and admins see no clinical content.

How it works: rules first (report type by keywords, sections, wording lists, negation check), so it works with **no AI at all**. If `LLM_API_KEY`
is set, an AI model improves the wording, but only after names, phones, emails and addresses are removed from the text; every AI sentence passes a
safety filter (no diagnosis, no doses, no "you have ...") and the rule-based result is the fallback. Code: `backend/app/services/insight_service.py`.

## 2. Tech stack

Backend: Python, FastAPI, SQLAlchemy, Pydantic, JWT + bcrypt, pypdf / pypdfium2, Tesseract OCR (pytesseract), PostgreSQL (SQLite for dev).
Frontend: React, Vite, Tailwind CSS, React Router, Axios, Recharts. Android app: Capacitor.

## 3. Folder structure

```
backend/app/         FastAPI application, APIs, services, schemas and database models
backend/tests/       Backend pytest suite
backend/schema.sql   PostgreSQL schema
frontend/src/        React app, pages, components, services and tests
frontend/android/    Capacitor Android project
docs/                Architecture, feature guides, SRS and project report
```

## 4. Run locally

Requirements: Python 3.11+, Node 20+, (optional) Tesseract OCR. Create the local backend environment file from the example before starting the API:

```powershell
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
```

Edit `backend/.env` locally as needed. Set `JWT_SECRET` to a unique random value of at least 32 characters and add optional API keys only if you use those integrations. The file is ignored by Git; never commit API keys, passwords or other secret values. Keep `OTP_DEMO_MODE=true` only for local demos; use `false` outside development.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed_demo         # creates demo accounts (see below)
uvicorn app.main:app --reload   # API docs: http://localhost:8000/docs
```

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173  (proxies /api to port 8000)
```

In VS Code: Ctrl+Shift+P -> "Tasks: Run Task" -> "Run everything (backend + frontend)".

### Demo accounts (password for all: `Demo@12345`)

Created by `python -m app.seed_demo`. They are people only: **no reports, history or prescriptions are created**.

| Role | Email |
|---|---|
| Admin | admin@healthwise.demo.com |
| Doctor (Dr. Anjali Sharma) | anjali.sharma@healthwise.demo.com |
| Employee (Priya Joshi) | priya.joshi@healthwise.demo.com |
| Patient (Rahul Patil) | rahul.patil@healthwise.demo.com |
| Pharmacy (MediCare Pharmacy Staff) | pharmacy@healthwise.demo.com |

Public sign-up is closed. On a brand new database with no users, the login page offers to create the first administrator.

### Environment variables (`backend/.env`, see `backend/.env.example`)

Main settings include `DATABASE_URL` (empty = SQLite; PostgreSQL: `postgresql+psycopg2://user:pass@host:5432/db`), `JWT_SECRET`,
`LLM_API_KEY` and `GEMINI_API_KEY` (optional model integrations), `GEMINI_MODEL`, `UPLOAD_DIR`, `MAX_FILE_SIZE`, `TESSERACT_CMD` (optional),
`CORS_ORIGINS`, and `OTP_DEMO_MODE`. Notification channel settings such as VAPID and SMTP credentials are optional; see
[docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md). Use a secret manager or deployment environment for production credentials.

### OCR (only for scans and photos)

Install Tesseract (Windows installer: github.com/UB-Mannheim/tesseract/wiki; Ubuntu `sudo apt install tesseract-ocr`; the Docker image includes it).
`GET /api/health` shows `ocr_available`. Without OCR, text PDFs and TXT files still work and scans return "OCR is not configured".

## 5. Demo script (about 5 minutes)

1. Log in as **Employee** -> *Upload Report* -> pick Rahul Patil -> upload a real-format laboratory report (for example `backend/tests/fixtures/kamal_diagnostic_sample_report.pdf`, or any open-licence sample report PDF you have). A file that is not a health report is rejected and not saved.
2. Log in as **Patient**: the reports show "Waiting for doctor review" and no values yet.
3. Log in as **Doctor**: dashboard shows 2 reports waiting -> open one: extracted values, AI analysis, comparison with the earlier report, trends. Click *Mark as Reviewed*, add a note, a recommendation and a prescription.
4. **Patient** again: sees the analysis, the doctor's note, recommendation, prescription and the timeline.
5. **Pharmacy**: open the prescription, dispense part of it (stock goes down). **Patient** sees the status.
6. **Admin**: dashboard statistics and the audit log of every step.
7. **Any report type**: as Employee upload other real-format reports (an X-ray or CT report, an ECG report, a discharge summary, a prescription). No generated text reports are shipped with the project.
   As Doctor open each one: type label, key statements, red flags, suggestions and draft patient tips ("Use as my advice").
   As Patient (after the doctor reviews) only the general tips appear. A file that is not a health report is still rejected.

### Assistant Q&A demo and question-bank maintenance

The patient assistant uses a curated local Q&A bank for app guidance and safety education. Questions about a patient's reports, appointments, prescriptions, or doctor advice still go through the existing authenticated database handlers. No patient data is seeded for this demo.

1. Sign in as the seeded patient (`rahul.patil@healthwise.demo.com`, password `Demo@12345`) and open **Ask HealthWise**.
2. Ask “Can patients upload their own lab reports?” The assistant explains that uploads are performed by hospital staff.
3. Ask “Where can I see my past reports?” The assistant points to Reports or Health History. The seeded account has no reports, so ask “What is my latest HbA1c result?” to see the truthful empty-record response; no example result is fabricated.
4. Ask “Can this app diagnose me?” to see the safety refusal and disclaimer. The emergency escalation is covered by the automated safety test; do not describe a real emergency as a demo prompt.
5. Change the assistant language to Hindi or Marathi and ask where past reports are shown.

The source catalog is `backend/scripts/build_assistant_qa.py`; the generated JSONL is `backend/app/data/assistant_qa.jsonl`. Each of eight categories has 30 English questions with three paraphrases; priority questions also have Hindi and Marathi entries. To add or edit entries, update the catalog, keep app claims consistent with the cited source files, then regenerate, validate, evaluate, and run tests:

```powershell
cd backend
python scripts\build_assistant_qa.py
python scripts\validate_assistant_qa.py
python scripts\evaluate_assistant_qa.py
python -m pytest -q tests\test_assistant_knowledge.py tests\test_patient_assistant.py
```

The evaluator uses only the held-out 20% of question rows, checks canonical/paraphrased/typo/filler-word variants, and writes measured results to `docs/ASSISTANT_QA_EVALUATION.md`. Its voice cases are simulated text, not microphone accuracy measurements. The approach, demo notes, and viva questions are in `docs/ASSISTANT_QA_VIVA.md`.

The current held-out run has low retrieval coverage (7.4%) and 4.3% static-answer accuracy across all static cases. Treat this lexical Q&A layer as a prototype, not a production-quality general question-answering system; unmatched questions fall through to the existing assistant behavior. The evaluation report lists failures for manual review.

### Notifications and medicine reminders

The notification centre and medicine schedule are available from the app. A medicine reminder schedule remains proposed until the patient confirms it; ambiguous prescription instructions are not guessed. Patients can record doses as taken, snoozed or skipped. Local Android reminders are optional and separate from server push. See [docs/NOTIFICATIONS.md](docs/NOTIFICATIONS.md) before enabling external delivery or demonstrating reminders.

## 6. Tests

```bash
cd backend
python -m pytest -q
```
Covers backend authentication, role permissions, patient privacy, report processing, notifications, medicine schedules, file access and other hospital workflows. Frontend tests use Vitest:

```bash
cd frontend
npm test
```

## 7. Docker

In PowerShell:

```powershell
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
if (-not (Test-Path .env)) { Copy-Item backend\.env.example .env }
docker compose up --build       # open http://localhost:8080
```
Docker Compose reads the root `.env` for variable interpolation and loads `backend/.env` into the backend service. Set the same `JWT_SECRET`
and any optional model API keys in the root `.env`; edit both files as needed. Both `.env` files are ignored by Git. The Compose PostgreSQL
credentials and fallback JWT secret are development defaults only; replace them before any shared or production deployment.

Services: `frontend` (nginx), `backend` (FastAPI + Tesseract), `postgres`. Seed demo accounts with
`docker compose exec backend python -m app.seed_demo`.

## 8. Limitations

- Free-text analysis is wording-based: it can miss or misread a statement, so it supports the doctor and never replaces reading the original.
  Reports are read in English only.
- Only numeric lab results are analysed ("Negative", "<0.5" are skipped); the parser knows about 45 common parameters (add more in `services/parameter_catalog.py`).
- OCR quality depends on the scan; a name-mismatch warning helps catch wrong-patient uploads, but doctors must verify values against the original.
- Logout is client-side (no token blacklist); no password reset by email.
- Prescriptions expire 30 days after issue (configurable constant); stock tracking is simple.

## 9. Future scope

Telemedicine, external lab/insurance/payment-provider integrations, broader hospital-wide analytics, digital prescription signing, native Android/iOS push delivery, and clinician-reviewed translations for clinical content.
