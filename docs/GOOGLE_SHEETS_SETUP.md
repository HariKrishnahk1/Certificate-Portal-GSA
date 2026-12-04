# Live Google Sheets Setup Guide

This portal reads student records **live** from two independent Google Spreadsheets (one managed by **Deepika**, one managed by **Divya**). Static Excel files are never used.

You can connect your Google Sheets using **either** method below:

---

## Method 1: Quick Link-Shared Sync (No Google Cloud Console Needed)
If `GOOGLE_SERVICE_ACCOUNT_JSON` is left blank on the server, the portal automatically syncs directly from your live Google Sheet using Google's live CSV export:

1. Open **Deepika's Google Sheet** (and **Divya's Google Sheet** separately).
2. Ensure row 1 has the required column headers:
   | Name | Email |
   | :--- | :--- |
   | Arun Kumar | arun@gmail.com |
3. Click **Share** (top-right) → under **General access**, change **Restricted** to **Anyone with the link** → **Viewer** → **Done**.
4. Copy the Google Sheet URL and paste it in the Admin Dashboard → click **Test** → **Save Sheet**.

Any new rows or name/email edits in the Google Sheet reflect live automatically.

---

## Method 2: Private Sheets via Google Service Account (Google Sheets API v4)
Use this method if your spreadsheets must stay **Restricted** (not shared via link):

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create/select a project.
2. Go to **APIs & Services → Library** → enable **Google Sheets API**.
3. Go to **APIs & Services → Credentials → Create Credentials → Service Account** → create and download a **JSON** key.
4. Set `GOOGLE_SERVICE_ACCOUNT_JSON` on your server (full JSON content on Render, or file path locally).
5. Share both Google Sheets as **Viewer** with the service account's `client_email` (displayed in the Admin Dashboard).
