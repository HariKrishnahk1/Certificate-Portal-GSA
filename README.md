# Dual Admin Certificate Portal

A production-ready full-stack web application enabling **two independent administrators (Deepika and Divya)** to each manage their own live Google Spreadsheet and certificate template, while allowing students to log in using **only their registered email address** to preview and download all eligible PDF certificates.

## Key Features
- **Strict Admin Isolation**: Deepika and Divya have separate authenticated dashboards, separate Google Sheets, separate certificate templates, and separate placement/typography settings. Cross-admin API access is blocked (`403 Forbidden`).
- **Live Google Sheets API v4 Sync**: Reads `Name` and `Email` columns dynamically using server-side Service Account credentials, normalizes emails, ignores empty rows, detects invalid/duplicate records, caches with a configurable TTL, and degrades gracefully if one sheet is temporarily unavailable.
- **Visual Certificate Name Editor**: Interactive drag/click placement, box width resizing, X/Y coordinates, font family, font size, bold/regular toggle, color picker, left/center/right alignment, live sample preview, and server-side **Test Certificate** preview + PDF verification.
- **High-Quality PDF & ZIP Generation**: Preserves original template dimensions, proportions, and quality for `PNG`, `JPG`, `JPEG`, and `PDF` templates, rendering crisp vector text via ReportLab and bundling multiple certificates into a ZIP archive.
- **Passwordless Student Portal**: Students enter only their email address. Case-insensitive & whitespace-trimmed lookup matches across both live Google Sheets and generates descriptive PDFs (`Deepika_Arun_Kumar_Certificate.pdf`, `Divya_Arun_Kumar_Certificate.pdf`).
- **Render-Ready Persistent Storage**: Uploaded templates are stored as binary objects in PostgreSQL (`admin_configurations.template_data`), avoiding ephemeral local filesystem issues on Render.

## Project Structure
```text
├── backend/
│   ├── app/
│   │   ├── config.py           # Environment & database URL normalization
│   │   ├── database.py         # SQLAlchemy engine & session dependency
│   │   ├── models.py           # Admin & AdminConfiguration tables
│   │   ├── schemas.py          # Pydantic request/response schemas
│   │   ├── security.py         # Bcrypt hashing, JWT auth, rate limiting
│   │   ├── google_sheets.py    # Google Sheets API v4 client, parser & cache
│   │   ├── certificate.py      # Pillow/pypdfium2 previews, ReportLab/pypdf PDF & ZIP
│   │   ├── main.py             # FastAPI app, CORS, health check & admin seeding
│   │   └── routers/
│   │       ├── auth.py         # Admin login/logout/me
│   │       ├── admin.py        # Sheet sync, template upload, editor & test endpoints
│   │       └── student.py      # Student email login, previews, PDF & ZIP downloads
│   ├── fonts/                  # Bundled TrueType (.ttf) certificate fonts
│   ├── tests/                  # End-to-end test suite covering all 14 scenarios
│   └── requirements.txt
├── frontend/
│   ├── public/fonts/           # Matching TrueType fonts for WYSIWYG editor
│   ├── src/
│   │   ├── api/client.js       # Fetch & authenticated blob download helpers
│   │   ├── components/         # CertificateEditor, ProtectedRoute, StatusBadge
│   │   └── pages/              # HomePage, StudentDashboard, AdminLoginPage, AdminDashboard
│   └── package.json
├── scripts/hash_password.py    # Generate bcrypt hashes for env vars
├── docs/
│   ├── GOOGLE_SHEETS_SETUP.md
│   └── RENDER_DEPLOYMENT.md
├── render.yaml
└── .env.example
```

## Local Development Setup

### 1. Configure Environment Variables
Copy `.env.example` to `.env` and generate password hashes:
```bash
python scripts/hash_password.py 0221
```
Paste the hashes into `ADMIN_1_PASSWORD_HASH` and `ADMIN_2_PASSWORD_HASH` in `.env`, and set `GOOGLE_SERVICE_ACCOUNT_JSON`.

### 2. Run Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Run Automated Test Suite
```bash
cd backend
pytest -v
```

## Documentation
- [Google Sheets Setup Guide](docs/GOOGLE_SHEETS_SETUP.md)
- [Render Deployment Guide](docs/RENDER_DEPLOYMENT.md)
