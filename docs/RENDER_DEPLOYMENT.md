# Render Production Deployment Guide (Single Web Service + Built-In SQLite)

This application deploys as a **single Render Web Service** using Python's **built-in SQLite** (no external database server required):
- FastAPI serves both the `/api/*` backend AND the compiled React frontend (`frontend/dist`) from one URL.
- SQLite (`backend/certificate_portal.db` by default) stores admin accounts, configurations, and uploaded certificate templates with zero external database setup.

> **Important Note on Render Free Plan:**
> Render's free Web Service filesystem is ephemeral—when the service redeploys or spins down after inactivity, local files (including `certificate_portal.db`) reset.
> If you want uploaded templates and Sheet URLs to survive restarts/redeploys, either:
> - Attach a **Render Persistent Disk** (requires Starter plan or higher) at `/var/data` and set `DATABASE_URL=sqlite:////var/data/certificate_portal.db`, **or**
> - Paste a free external Postgres URL (e.g. Neon/Supabase) into `DATABASE_URL`.

---

## Step 1: Generate Admin Password Hashes
Run the helper script locally so plaintext passwords are never placed in code or config:

```bash
python scripts/hash_password.py 0221
```
Run it twice (once for `ADMIN_1_PASSWORD_HASH`, once for `ADMIN_2_PASSWORD_HASH`) so each admin gets a unique salted bcrypt hash.

## Step 2: Deploy on Render

### Option A: Blueprint (`render.yaml`)
1. Push this repository to GitHub/GitLab.
2. In Render Dashboard, click **New + → Blueprint** and select your repository.
3. Render automatically creates the single Web Service `dual-admin-cert-portal` configured with built-in SQLite.

### Option B: Manual Web Service Setup
1. Click **New + → Web Service** and connect your repository:
   - **Language / Runtime**: `Python 3`
   - **Root Directory**: *(leave empty / project root)*
   - **Build Command**:
     ```bash
     pip install -r backend/requirements.txt && cd frontend && npm install && npm run build
     ```
   - **Start Command**:
     ```bash
     cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT
     ```
   - **Health Check Path**: `/api/health`

## Step 3: Set Environment Variables on the Web Service
- `ENVIRONMENT`: `production`
- `DATABASE_URL`: *(leave empty for built-in `backend/certificate_portal.db`, or `sqlite:////var/data/certificate_portal.db` if using a Render Persistent Disk)*
- `SECRET_KEY`: Long random secret string *(auto-generated if using `render.yaml`)*
- `GOOGLE_SERVICE_ACCOUNT_JSON`: Full JSON content of your Google Service Account key
- `ADMIN_1_NAME`: `Deepika`
- `ADMIN_1_EMAIL`: `deepikadp1830@gmail.com`
- `ADMIN_1_PASSWORD_HASH`: First bcrypt hash from Step 1
- `ADMIN_2_NAME`: `Divya`
- `ADMIN_2_EMAIL`: `divya020207@gmail.com`
- `ADMIN_2_PASSWORD_HASH`: Second bcrypt hash from Step 1
- `SHEETS_CACHE_TTL_SECONDS`: `20`

## Step 4: Post-Deploy Verification
1. Visit `https://<your-service>.onrender.com/api/health` → expect `{"status":"ok","database":"connected"}`.
2. Open `https://<your-service>.onrender.com/`.
3. Enter **Deepika**'s email (`deepikadp1830@gmail.com`) → enter password when prompted → connect Deepika's Google Sheet, upload Deepika's template, position the name, test, and click **Save & Publish Configuration**.
4. Log out, then enter **Divya**'s email (`divya020207@gmail.com`) → enter password when prompted → connect Divya's Google Sheet, upload Divya's template, position the name, test, and click **Save & Publish Configuration**.
5. Return to `/` and test student logins with registered and unregistered email addresses.
