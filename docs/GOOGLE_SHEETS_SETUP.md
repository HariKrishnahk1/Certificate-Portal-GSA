# Google Sheets API v4 & Service Account Setup Guide

This portal reads student records **live** from two independent Google Spreadsheets (one managed by **Deepika**, one managed by **Divya**) using a server-side Google Service Account. Static Excel files are never used.

---

## 1. Create a Google Cloud Project & Enable Google Sheets API
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g., `dual-admin-certificate-portal`) or select an existing one.
3. Navigate to **APIs & Services → Library**.
4. Search for **Google Sheets API** and click **Enable**.

## 2. Create a Service Account & Download JSON Key
1. Navigate to **APIs & Services → Credentials**.
2. Click **Create Credentials → Service Account**.
3. Give it a name (e.g., `certificate-portal-sheets-reader`) and click **Create and Continue**, then **Done**.
4. Click the created service account email (e.g., `certificate-portal-sheets-reader@your-project.iam.gserviceaccount.com`).
5. Go to the **Keys** tab → **Add Key → Create new key → JSON** → **Create**.
6. Keep the downloaded `.json` key file secure. **Never commit it to Git or put it in frontend code.**

## 3. Configure the Backend Environment Variable
- **On Render**: Open the JSON key file, copy the entire single-line/multi-line JSON object, and paste it as the value of `GOOGLE_SERVICE_ACCOUNT_JSON`.
- **Locally**: Either paste the JSON string into `.env` or set `GOOGLE_SERVICE_ACCOUNT_JSON=C:\path\to\service-account.json`.

## 4. Prepare Both Independent Google Spreadsheets
Create **two separate Google Spreadsheets**:
- **Deepika's Spreadsheet**
- **Divya's Spreadsheet**

Each spreadsheet must have a header row with these exact required columns:

| Name | Email |
| :--- | :--- |
| Arun Kumar | arun@gmail.com |
| Priya | priya@gmail.com |

Notes:
- Empty rows are ignored automatically.
- Emails are trimmed and compared case-insensitively (`ARUN@GMAIL.COM` works).
- Duplicate emails and malformed rows are detected and shown separately in the Admin Dashboard.

## 5. Share Both Spreadsheets with the Service Account
For **both** Deepika's sheet and Divya's sheet:
1. Open the Google Sheet and click **Share** (top-right).
2. Paste the **Service Account email** (e.g., `certificate-portal-sheets-reader@your-project.iam.gserviceaccount.com`) — you can also copy this directly from the Admin Dashboard once deployed!
3. Set permission to **Viewer** (read-only).
4. Uncheck "Notify people" and click **Share**.

## 6. Connect Each Sheet in the Respective Admin Dashboard
1. On the portal homepage, enter **Deepika**'s email (`deepikadp1830@gmail.com`) and password → paste Deepika's Google Sheet URL → enter tab name (optional, defaults to first tab) → click **Test** → click **Save Sheet**.
2. Log out, then enter **Divya**'s email (`divya020207@gmail.com`) and password → paste Divya's Google Sheet URL → enter tab name (optional) → click **Test** → click **Save Sheet**.
3. Any student added or edited in either Google Sheet becomes eligible immediately (within the `SHEETS_CACHE_TTL_SECONDS` window, default 20s, or instantly via **Refresh Data**).
