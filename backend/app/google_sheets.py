from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import get_settings
from app.schemas import (
    DuplicateStudentRecord,
    InvalidStudentRecord,
    SheetSyncResponse,
    StudentRecord,
)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
SPREADSHEET_URL_REGEX = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")
SPREADSHEET_GID_REGEX = re.compile(r"[#&?]gid=(\d+)")
SPREADSHEET_ID_REGEX = re.compile(r"^[a-zA-Z0-9-_]{15,120}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GoogleSheetsError(Exception):
    """Domain exception for Google Sheets configuration or API errors."""


def extract_spreadsheet_id(url_or_id: str) -> str:
    raw = (url_or_id or "").strip()
    if not raw:
        raise GoogleSheetsError("Google Spreadsheet URL or ID is required.")

    match = SPREADSHEET_URL_REGEX.search(raw)
    if match:
        return match.group(1)

    if SPREADSHEET_ID_REGEX.match(raw):
        return raw

    raise GoogleSheetsError(
        "Invalid Google Spreadsheet URL or ID. Paste the full Google Sheets URL or its spreadsheet ID."
    )


def extract_gid(url_or_id: Optional[str]) -> Optional[str]:
    if not url_or_id:
        return None
    match = SPREADSHEET_GID_REGEX.search(url_or_id)
    return match.group(1) if match else None


def _load_service_account_info() -> dict:
    settings = get_settings()
    raw = settings.google_service_account_json
    if not raw:
        raise GoogleSheetsError(
            "GOOGLE_SERVICE_ACCOUNT_JSON is not configured on the server."
        )

    cleaned = raw.strip()
    if (cleaned.startswith("'") and cleaned.endswith("'")) or (
        cleaned.startswith('"') and cleaned.endswith('"') and '\\"' in cleaned
    ):
        cleaned = cleaned[1:-1].strip()

    if cleaned.startswith("{"):
        try:
            info = json.loads(cleaned, strict=False)
            if isinstance(info.get("private_key"), str):
                info["private_key"] = info["private_key"].replace("\\n", "\n")
            return info
        except json.JSONDecodeError as exc:
            raise GoogleSheetsError(
                "GOOGLE_SERVICE_ACCOUNT_JSON contains invalid JSON."
            ) from exc

    if os.path.isfile(cleaned):
        try:
            with open(cleaned, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise GoogleSheetsError(
                f"Failed to read Google Service Account JSON file: {exc}"
            ) from exc

    raise GoogleSheetsError(
        "GOOGLE_SERVICE_ACCOUNT_JSON must be valid JSON content or an existing file path."
    )


def get_service_account_email() -> Optional[str]:
    try:
        info = _load_service_account_info()
        return info.get("client_email")
    except GoogleSheetsError:
        return None


def _build_sheets_service():
    info = _load_service_account_info()
    credentials = service_account.Credentials.from_service_account_info(
        info, scopes=SCOPES
    )
    return build("sheets", "v4", credentials=credentials, cache_discovery=False)


def _fetch_via_public_csv(
    spreadsheet_id: str,
    worksheet_name: Optional[str],
    gid: Optional[str] = None,
) -> Tuple[str, str, List[str], List[List[str]]]:
    """
    Zero-credential live Google Sheets sync for sheets shared as
    'Anyone with the link -> Viewer'.
    """
    requested_tab = (worksheet_name or "").strip()
    if requested_tab:
        encoded_tab = urllib.parse.quote(requested_tab)
        csv_url = (
            f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            f"/gviz/tq?tqx=out:csv&sheet={encoded_tab}"
        )
        resolved_tab = requested_tab
    elif gid:
        csv_url = (
            f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            f"/export?format=csv&gid={gid}"
        )
        resolved_tab = f"gid:{gid}"
    else:
        csv_url = (
            f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            f"/export?format=csv"
        )
        resolved_tab = "Sheet1"

    try:
        resp = httpx.get(csv_url, follow_redirects=True, timeout=15.0)
    except Exception as exc:
        raise GoogleSheetsError(f"Unable to reach Google Sheets: {exc}") from exc

    content_type = (resp.headers.get("content-type") or "").lower()
    final_url = str(resp.url).lower()

    if resp.status_code in (401, 403) or "accounts.google.com" in final_url or "text/html" in content_type:
        raise GoogleSheetsError(
            "This Google Sheet is private. Open Share on your Google Sheet and set "
            "'Anyone with the link -> Viewer' (or configure GOOGLE_SERVICE_ACCOUNT_JSON)."
        )
    if resp.status_code == 404:
        raise GoogleSheetsError(
            "Google Spreadsheet not found (404). Verify the Google Sheet URL."
        )
    if resp.status_code >= 400:
        raise GoogleSheetsError(
            f"Failed to fetch Google Sheet CSV (HTTP {resp.status_code})."
        )

    decoded = resp.content.decode("utf-8-sig", errors="replace")
    rows = [list(row) for row in csv.reader(io.StringIO(decoded))]
    return "Live Google Sheet (Link Shared)", resolved_tab, [resolved_tab], rows


def default_fetch_sheet_data(
    spreadsheet_id: str,
    worksheet_name: Optional[str],
    gid: Optional[str] = None,
) -> Tuple[str, str, List[str], List[List[str]]]:
    """
    Fetches metadata and A:Z rows from Google Sheets.
    Uses Google Sheets API v4 when GOOGLE_SERVICE_ACCOUNT_JSON is configured;
    otherwise falls back to live public CSV export for link-shared sheets.
    """
    settings = get_settings()
    if not settings.google_service_account_json:
        return _fetch_via_public_csv(spreadsheet_id, worksheet_name, gid=gid)

    service = _build_sheets_service()
    try:
        meta = (
            service.spreadsheets()
            .get(
                spreadsheetId=spreadsheet_id,
                fields="properties.title,sheets.properties.title",
            )
            .execute()
        )
    except HttpError as exc:
        status_code = getattr(exc.resp, "status", None)
        if status_code == 403:
            raise GoogleSheetsError(
                "Permission denied (403). Share this Google Sheet with the service account email as Viewer."
            ) from exc
        if status_code == 404:
            raise GoogleSheetsError(
                "Google Spreadsheet not found (404). Verify the URL/ID and sharing permissions."
            ) from exc
        raise GoogleSheetsError(f"Google Sheets API error ({status_code}): {exc}") from exc
    except Exception as exc:
        raise GoogleSheetsError(f"Unable to reach Google Sheets API: {exc}") from exc

    spreadsheet_title = meta.get("properties", {}).get("title", "Untitled Spreadsheet")
    available_worksheets = [
        s.get("properties", {}).get("title", "")
        for s in meta.get("sheets", [])
        if s.get("properties", {}).get("title")
    ]
    if not available_worksheets:
        raise GoogleSheetsError("The Google Spreadsheet has no worksheets/tabs.")

    requested_tab = (worksheet_name or "").strip()
    if requested_tab:
        # Case-insensitive fallback match if user typed slightly different casing
        exact_match = next(
            (t for t in available_worksheets if t == requested_tab), None
        )
        ci_match = next(
            (t for t in available_worksheets if t.lower() == requested_tab.lower()),
            None,
        )
        target_tab = exact_match or ci_match
        if not target_tab:
            raise GoogleSheetsError(
                f"Worksheet '{requested_tab}' not found. Available tabs: {', '.join(available_worksheets)}"
            )
    else:
        target_tab = available_worksheets[0]

    escaped_tab = target_tab.replace("'", "''")
    range_name = f"'{escaped_tab}'!A:Z"

    try:
        values_resp = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=range_name)
            .execute()
        )
    except HttpError as exc:
        status_code = getattr(exc.resp, "status", None)
        raise GoogleSheetsError(
            f"Failed to read worksheet '{target_tab}' (HTTP {status_code})."
        ) from exc
    except Exception as exc:
        raise GoogleSheetsError(
            f"Error reading worksheet '{target_tab}': {exc}"
        ) from exc

    rows: List[List[str]] = values_resp.get("values", [])
    return spreadsheet_title, target_tab, available_worksheets, rows


# Hookable fetcher for unit/integration tests without patching googleapiclient internals
_sheet_fetcher: Callable[
    [str, Optional[str]], Tuple[str, str, List[str], List[List[str]]]
] = default_fetch_sheet_data


def set_sheet_fetcher(
    fetcher: Optional[
        Callable[[str, Optional[str]], Tuple[str, str, List[str], List[List[str]]]]
    ],
) -> None:
    global _sheet_fetcher
    _sheet_fetcher = fetcher or default_fetch_sheet_data


def parse_sheet_rows(rows: List[List[str]]) -> Dict[str, Any]:
    """
    Parses Name and Email columns dynamically from raw Google Sheet rows.
    Ignores empty rows, normalizes emails, detects invalid and duplicate entries.
    """
    if not rows:
        raise GoogleSheetsError(
            "The worksheet is empty. Add a header row with 'Name' and 'Email' columns."
        )

    header_row_index: Optional[int] = None
    headers: List[str] = []
    for idx, row in enumerate(rows):
        if any(str(cell).strip() for cell in row):
            header_row_index = idx
            headers = [str(cell).strip().lower() for cell in row]
            break

    if header_row_index is None:
        raise GoogleSheetsError(
            "The worksheet has no header row. Expected 'Name' and 'Email' columns."
        )

    name_idx = _find_column_index(
        headers,
        ("name", "full name", "student name", "participant name", "candidate name"),
    )
    email_idx = _find_column_index(
        headers,
        ("email", "email address", "student email", "email id", "e-mail", "mail", "mail id"),
    )

    missing = []
    if name_idx is None:
        missing.append("Name")
    if email_idx is None:
        missing.append("Email")
    if missing:
        raise GoogleSheetsError(
            f"Missing required column(s): {', '.join(missing)}. Found columns: {', '.join(h for h in headers if h) or 'none'}."
        )

    valid_records: List[StudentRecord] = []
    invalid_records: List[InvalidStudentRecord] = []
    duplicate_records: List[DuplicateStudentRecord] = []
    seen_emails: Dict[str, int] = {}
    total_rows_read = 0

    for offset, raw_row in enumerate(rows[header_row_index + 1 :], start=header_row_index + 2):
        # Ignore completely empty rows
        if not any(str(cell).strip() for cell in raw_row):
            continue

        total_rows_read += 1
        raw_name = str(raw_row[name_idx]).strip() if name_idx < len(raw_row) else ""
        raw_email = str(raw_row[email_idx]).strip() if email_idx < len(raw_row) else ""
        norm_email = raw_email.lower()

        if not raw_name and not norm_email:
            continue

        if not raw_name:
            invalid_records.append(
                InvalidStudentRecord(
                    row_number=offset,
                    name=raw_name,
                    email=norm_email,
                    reason="Missing student name",
                )
            )
            continue

        if not norm_email or not EMAIL_REGEX.match(norm_email):
            invalid_records.append(
                InvalidStudentRecord(
                    row_number=offset,
                    name=raw_name,
                    email=raw_email,
                    reason="Missing or invalid email address",
                )
            )
            continue

        if norm_email in seen_emails:
            duplicate_records.append(
                DuplicateStudentRecord(
                    row_number=offset,
                    name=raw_name,
                    email=norm_email,
                    first_row=seen_emails[norm_email],
                )
            )
            continue

        seen_emails[norm_email] = offset
        valid_records.append(
            StudentRecord(row_number=offset, name=raw_name, email=norm_email)
        )

    return {
        "total_rows_read": total_rows_read,
        "valid_records": valid_records,
        "invalid_records": invalid_records,
        "duplicate_records": duplicate_records,
    }


def _find_column_index(headers: List[str], candidates: Tuple[str, ...]) -> Optional[int]:
    for candidate in candidates:
        for idx, h in enumerate(headers):
            if h == candidate:
                return idx
    return None


@dataclass
class _CacheEntry:
    response: SheetSyncResponse
    cached_at_monotonic: float


_cache_lock = threading.Lock()
_sheet_cache: Dict[Tuple[int, str, str], _CacheEntry] = {}


def invalidate_admin_sheet_cache(admin_id: Optional[int] = None) -> None:
    with _cache_lock:
        if admin_id is None:
            _sheet_cache.clear()
        else:
            keys = [k for k in _sheet_cache if k[0] == admin_id]
            for k in keys:
                del _sheet_cache[k]


def sync_admin_sheet(
    admin_id: int,
    spreadsheet_id: Optional[str],
    worksheet_name: Optional[str],
    force_refresh: bool = False,
    spreadsheet_url: Optional[str] = None,
) -> SheetSyncResponse:
    if not spreadsheet_id:
        return SheetSyncResponse(
            connected=False,
            error_message="No Google Spreadsheet URL configured yet.",
        )

    settings = get_settings()
    ttl = max(0, settings.sheets_cache_ttl_seconds)
    cache_key = (admin_id, spreadsheet_id, (worksheet_name or "").strip().lower())

    if not force_refresh and ttl > 0:
        with _cache_lock:
            entry = _sheet_cache.get(cache_key)
            if entry and (time.monotonic() - entry.cached_at_monotonic) < ttl:
                cached_resp = entry.response.model_copy(update={"from_cache": True})
                return cached_resp

    try:
        gid = extract_gid(spreadsheet_url)
        if _sheet_fetcher is default_fetch_sheet_data:
            title, resolved_tab, available_tabs, rows = default_fetch_sheet_data(
                spreadsheet_id, worksheet_name, gid=gid
            )
        else:
            title, resolved_tab, available_tabs, rows = _sheet_fetcher(
                spreadsheet_id, worksheet_name
            )
        parsed = parse_sheet_rows(rows)
        response = SheetSyncResponse(
            connected=True,
            spreadsheet_id=spreadsheet_id,
            spreadsheet_title=title,
            worksheet_name=resolved_tab,
            available_worksheets=available_tabs,
            total_rows_read=parsed["total_rows_read"],
            valid_count=len(parsed["valid_records"]),
            invalid_count=len(parsed["invalid_records"]),
            duplicate_count=len(parsed["duplicate_records"]),
            valid_records=parsed["valid_records"],
            invalid_records=parsed["invalid_records"],
            duplicate_records=parsed["duplicate_records"],
            from_cache=False,
            last_synced_at=datetime.now(timezone.utc),
            error_message=None,
        )
        with _cache_lock:
            _sheet_cache[cache_key] = _CacheEntry(
                response=response,
                cached_at_monotonic=time.monotonic(),
            )
        return response
    except GoogleSheetsError as exc:
        return SheetSyncResponse(
            connected=False,
            spreadsheet_id=spreadsheet_id,
            worksheet_name=worksheet_name,
            last_synced_at=datetime.now(timezone.utc),
            error_message=str(exc),
        )
    except Exception as exc:
        return SheetSyncResponse(
            connected=False,
            spreadsheet_id=spreadsheet_id,
            worksheet_name=worksheet_name,
            last_synced_at=datetime.now(timezone.utc),
            error_message=f"Unexpected error syncing Google Sheet: {exc}",
        )
