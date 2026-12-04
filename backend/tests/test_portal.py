import io
import zipfile
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.google_sheets import GoogleSheetsError, set_sheet_fetcher
from app.security import student_login_limiter


def make_png_bytes(width: int = 1200, height: int = 850, color: Tuple[int, int, int] = (245, 248, 255)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, width - 20, height - 20], outline=(30, 64, 175), width=6)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_jpg_bytes(width: int = 1400, height: int = 990) -> bytes:
    img = Image.new("RGB", (width, height), (255, 251, 235))
    draw = ImageDraw.Draw(img)
    draw.rectangle([24, 24, width - 24, height - 24], outline=(180, 83, 9), width=6)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def make_pdf_bytes(width: int = 842, height: int = 595) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(width), float(height)))
    c.setStrokeColorRGB(0.1, 0.3, 0.7)
    c.setLineWidth(4)
    c.rect(20, 20, width - 40, height - 40)
    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(width / 2, height - 100, "Certificate of Achievement")
    c.save()
    return buf.getvalue()


def login_admin(client, email: str, password: str = "0221") -> Tuple[str, int]:
    res = client.post("/api/auth/admin/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    return data["access_token"], data["admin"]["id"]


def setup_mock_sheets(sheet_map: Dict[str, List[List[str]]], failing_ids: Optional[set] = None):
    failing_ids = failing_ids or set()

    def fetcher(spreadsheet_id: str, worksheet_name: Optional[str]):
        if spreadsheet_id in failing_ids:
            raise GoogleSheetsError("Simulated temporary Google Sheets API outage (503)")
        if spreadsheet_id not in sheet_map:
            raise GoogleSheetsError(f"Spreadsheet {spreadsheet_id} not found (404)")
        tab = worksheet_name or "Sheet1"
        return f"Sheet-{spreadsheet_id}", tab, [tab, "Archive"], sheet_map[spreadsheet_id]

    set_sheet_fetcher(fetcher)


def configure_both_admins(client, sheet_data: Dict[str, List[List[str]]]):
    setup_mock_sheets(sheet_data)

    deepika_token, deepika_id = login_admin(client, "deepikadp1830@gmail.com")
    divya_token, divya_id = login_admin(client, "divya020207@gmail.com")

    # Deepika configures her sheet & uploads PNG template
    r1 = client.put(
        "/api/admin/sheet-config",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "spreadsheet_url_or_id": "https://docs.google.com/spreadsheets/d/DEEPIKA_SHEET_1234567890/edit",
            "worksheet_name": "Students",
        },
    )
    assert r1.status_code == 200 and r1.json()["sync"]["connected"] is True

    r2 = client.post(
        "/api/admin/template",
        headers={"Authorization": f"Bearer {deepika_token}"},
        files={"file": ("deepika_cert.png", make_png_bytes(1200, 850), "image/png")},
    )
    assert r2.status_code == 200

    r3 = client.put(
        "/api/admin/config",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "name_position_x": 200,
            "name_position_y": 380,
            "name_box_width": 800,
            "font_size": 52,
            "font_family": "Playfair Display",
            "font_weight": "bold",
            "font_color": "#1e3a8a",
            "text_alignment": "center",
            "publish": True,
        },
    )
    assert r3.status_code == 200 and r3.json()["configuration_status"] == "published"

    # Divya configures her sheet & uploads PDF template (different format & dimensions!)
    r4 = client.put(
        "/api/admin/sheet-config",
        headers={"Authorization": f"Bearer {divya_token}"},
        json={
            "spreadsheet_url_or_id": "https://docs.google.com/spreadsheets/d/DIVYA_SHEET_9876543210/edit",
            "worksheet_name": "Sheet1",
        },
    )
    assert r4.status_code == 200 and r4.json()["sync"]["connected"] is True

    r5 = client.post(
        "/api/admin/template",
        headers={"Authorization": f"Bearer {divya_token}"},
        files={"file": ("divya_cert.pdf", make_pdf_bytes(842, 595), "application/pdf")},
    )
    assert r5.status_code == 200

    r6 = client.put(
        "/api/admin/config",
        headers={"Authorization": f"Bearer {divya_token}"},
        json={
            "name_position_x": 120,
            "name_position_y": 290,
            "name_box_width": 600,
            "font_size": 36,
            "font_family": "Poppins",
            "font_weight": "bold",
            "font_color": "#991b1b",
            "text_alignment": "center",
            "publish": True,
        },
    )
    assert r6.status_code == 200 and r6.json()["configuration_status"] == "published"

    return (deepika_token, deepika_id), (divya_token, divya_id)


def test_health_and_admin_auth_and_isolation(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Invalid password rejected
    bad = client.post(
        "/api/auth/admin/login",
        json={"email": "deepikadp1830@gmail.com", "password": "wrong"},
    )
    assert bad.status_code == 401

    deepika_token, deepika_id = login_admin(client, "deepikadp1830@gmail.com")
    divya_token, divya_id = login_admin(client, "divya020207@gmail.com")
    assert deepika_id != divya_id

    # Case 14: Admin attempts to access the other admin's dashboard/config -> 403 Forbidden
    cross_1 = client.get(
        f"/api/admin/configs/{divya_id}",
        headers={"Authorization": f"Bearer {deepika_token}"},
    )
    assert cross_1.status_code == 403

    cross_2 = client.get(
        f"/api/admin/configs/{deepika_id}",
        headers={"Authorization": f"Bearer {divya_token}"},
    )
    assert cross_2.status_code == 403

    # Own config works
    own = client.get(
        f"/api/admin/configs/{deepika_id}",
        headers={"Authorization": f"Bearer {deepika_token}"},
    )
    assert own.status_code == 200


def test_sheet_parsing_validation_duplicates_and_empty_rows(client):
    sheet_data = {
        "DEEPIKA_SHEET_1234567890": [
            ["Name", "Email"],
            ["", ""],  # empty row ignored
            ["Arun Kumar", "  ARUN@GMAIL.COM  "],
            ["", "missingname@gmail.com"],  # invalid: missing name
            ["Bad Email", "not-an-email"],  # invalid: malformed email
            ["Arun Duplicate", "arun@gmail.com"],  # duplicate email
            ["Priya", "priya@gmail.com"],
        ]
    }
    setup_mock_sheets(sheet_data)
    deepika_token, _ = login_admin(client, "deepikadp1830@gmail.com")

    res = client.post(
        "/api/admin/sheet/test",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={"spreadsheet_url_or_id": "DEEPIKA_SHEET_1234567890", "worksheet_name": "Sheet1"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["connected"] is True
    assert body["total_rows_read"] == 5
    assert body["valid_count"] == 2
    assert body["invalid_count"] == 2
    assert body["duplicate_count"] == 1
    assert [r["email"] for r in body["valid_records"]] == ["arun@gmail.com", "priya@gmail.com"]


def test_student_login_single_dual_case_whitespace_invalid_and_downloads(client):
    sheets = {
        "DEEPIKA_SHEET_1234567890": [
            ["Name", "Email"],
            ["Arun Kumar (Deepika)", "arun@gmail.com"],
            ["Priya", "priya@gmail.com"],
        ],
        "DIVYA_SHEET_9876543210": [
            ["Name", "Email"],
            ["Arun K (Divya)", "arun@gmail.com"],
            ["Karthik", "karthik@gmail.com"],
        ],
    }
    (deepika_token, deepika_id), (divya_token, divya_id) = configure_both_admins(client, sheets)

    # Case 1: Only in Deepika's sheet
    res_priya = client.post("/api/student/login", json={"email": "priya@gmail.com"})
    assert res_priya.status_code == 200
    priya_data = res_priya.json()
    assert len(priya_data["certificates"]) == 1
    assert priya_data["certificates"][0]["issued_by"] == "Deepika"
    assert priya_data["certificates"][0]["filename"] == "Deepika_Priya_Certificate.pdf"

    # Case 6: Leading/trailing spaces
    res_priya_spaces = client.post("/api/student/login", json={"email": "   priya@gmail.com  "})
    assert res_priya_spaces.status_code == 200
    assert len(res_priya_spaces.json()["certificates"]) == 1

    # Priya cannot download Divya's certificate
    forbidden = client.get(
        f"/api/student/certificates/{divya_id}/download",
        headers={"Authorization": f"Bearer {priya_data['access_token']}"},
    )
    assert forbidden.status_code == 403

    # Case 2: Only in Divya's sheet
    res_karthik = client.post("/api/student/login", json={"email": "karthik@gmail.com"})
    assert res_karthik.status_code == 200
    karthik_data = res_karthik.json()
    assert len(karthik_data["certificates"]) == 1
    assert karthik_data["certificates"][0]["issued_by"] == "Divya"

    # Case 3 & 5: In BOTH sheets + uppercase characters
    res_arun = client.post("/api/student/login", json={"email": "ARUN@GMAIL.COM"})
    assert res_arun.status_code == 200
    arun_data = res_arun.json()
    assert len(arun_data["certificates"]) == 2
    by_issuer = {c["issued_by"]: c for c in arun_data["certificates"]}
    assert by_issuer["Deepika"]["student_name"] == "Arun Kumar (Deepika)"
    assert by_issuer["Divya"]["student_name"] == "Arun K (Divya)"

    arun_headers = {"Authorization": f"Bearer {arun_data['access_token']}"}

    # Single PDF download from Deepika (PNG template -> PDF preserving 1200x850 dimensions)
    pdf1_res = client.get(f"/api/student/certificates/{deepika_id}/download", headers=arun_headers)
    assert pdf1_res.status_code == 200
    assert pdf1_res.headers["content-type"] == "application/pdf"
    reader1 = PdfReader(io.BytesIO(pdf1_res.content))
    assert int(round(float(reader1.pages[0].mediabox.width))) == 1200
    assert int(round(float(reader1.pages[0].mediabox.height))) == 850
    assert "Arun Kumar (Deepika)" in reader1.pages[0].extract_text()

    # Single PDF download from Divya (PDF template -> PDF preserving 842x595 dimensions)
    pdf2_res = client.get(f"/api/student/certificates/{divya_id}/download", headers=arun_headers)
    assert pdf2_res.status_code == 200
    reader2 = PdfReader(io.BytesIO(pdf2_res.content))
    assert int(round(float(reader2.pages[0].mediabox.width))) == 842
    assert int(round(float(reader2.pages[0].mediabox.height))) == 595
    text2 = reader2.pages[0].extract_text()
    assert "Arun K (Divya)" in text2
    assert "Arun Kumar (Deepika)" not in text2  # Never cross-contaminates names!

    # Preview image endpoints
    prev1 = client.get(f"/api/student/certificates/{deepika_id}/preview", headers=arun_headers)
    assert prev1.status_code == 200 and prev1.content[:8] == b"\x89PNG\r\n\x1a\n"
    prev2 = client.get(f"/api/student/certificates/{divya_id}/preview", headers=arun_headers)
    assert prev2.status_code == 200 and prev2.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Case 12: Download All Certificates together as ZIP
    zip_res = client.get("/api/student/certificates/download-all", headers=arun_headers)
    assert zip_res.status_code == 200
    assert zip_res.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        names = zf.namelist()
        assert "Deepika_Arun_Kumar_Deepika_Certificate.pdf" in names
        assert "Divya_Arun_K_Divya_Certificate.pdf" in names

    # Case 4: Unregistered email
    unknown = client.post("/api/student/login", json={"email": "unknown@gmail.com"})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Invalid Email ID. Your email is not registered for any certificate."


def test_live_sheet_updates_template_change_position_and_partial_outage(client):
    sheets = {
        "DEEPIKA_SHEET_1234567890": [
            ["Name", "Email"],
            ["Arun Kumar", "arun@gmail.com"],
        ],
        "DIVYA_SHEET_9876543210": [
            ["Name", "Email"],
            ["Arun Kumar", "arun@gmail.com"],
        ],
    }
    (deepika_token, deepika_id), (divya_token, divya_id) = configure_both_admins(client, sheets)

    # Case 7 & 8: Student name updated & new student added in live sheet
    sheets["DEEPIKA_SHEET_1234567890"][1][0] = "Arun Kumar Updated"
    sheets["DEEPIKA_SHEET_1234567890"].append(["Meera Nair", "meera@gmail.com"])

    res_meera = client.post("/api/student/login", json={"email": "meera@gmail.com"})
    assert res_meera.status_code == 200
    assert res_meera.json()["certificates"][0]["student_name"] == "Meera Nair"

    res_arun = client.post("/api/student/login", json={"email": "arun@gmail.com"})
    assert res_arun.status_code == 200
    by_issuer = {c["issued_by"]: c for c in res_arun.json()["certificates"]}
    assert by_issuer["Deepika"]["student_name"] == "Arun Kumar Updated"
    assert by_issuer["Divya"]["student_name"] == "Arun Kumar"

    # Case 9 & 10: Admin changes template (to JPG) & adjusts name position; unpublished draft is hidden!
    up = client.post(
        "/api/admin/template",
        headers={"Authorization": f"Bearer {deepika_token}"},
        files={"file": ("new_template.jpg", make_jpg_bytes(1400, 990), "image/jpeg")},
    )
    assert up.status_code == 200
    assert up.json()["configuration_status"] == "draft"

    # While Deepika's new template is draft, Meera (only in Deepika's sheet) cannot download yet
    draft_check = client.post("/api/student/login", json={"email": "meera@gmail.com"})
    assert draft_check.status_code == 404

    # Test Certificate endpoint works before publishing
    test_png = client.post(
        "/api/admin/test-certificate",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "sample_name": "Sample Student",
            "name_position_x": 300,
            "name_position_y": 440,
            "name_box_width": 750,
            "font_size": 60,
            "font_family": "Great Vibes",
            "font_weight": "normal",
            "font_color": "#065f46",
            "text_alignment": "left",
        },
    )
    assert test_png.status_code == 200 and test_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Save & publish Deepika's new config with updated placement
    pub = client.put(
        "/api/admin/config",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "name_position_x": 300,
            "name_position_y": 440,
            "name_box_width": 750,
            "font_size": 60,
            "font_family": "Great Vibes",
            "font_weight": "normal",
            "font_color": "#065f46",
            "text_alignment": "left",
            "publish": True,
        },
    )
    assert pub.status_code == 200 and pub.json()["configuration_status"] == "published"

    res_meera_after = client.post("/api/student/login", json={"email": "meera@gmail.com"})
    assert res_meera_after.status_code == 200
    meera_pdf = client.get(
        f"/api/student/certificates/{deepika_id}/download",
        headers={"Authorization": f"Bearer {res_meera_after.json()['access_token']}"},
    )
    assert meera_pdf.status_code == 200
    r_meera = PdfReader(io.BytesIO(meera_pdf.content))
    assert int(round(float(r_meera.pages[0].mediabox.width))) == 1400
    assert int(round(float(r_meera.pages[0].mediabox.height))) == 990

    # Case 13: One Google Sheet becomes temporarily unavailable
    setup_mock_sheets(sheets, failing_ids={"DIVYA_SHEET_9876543210"})
    res_partial = client.post("/api/student/login", json={"email": "arun@gmail.com"})
    assert res_partial.status_code == 200
    partial_body = res_partial.json()
    assert len(partial_body["certificates"]) == 1
    assert partial_body["certificates"][0]["issued_by"] == "Deepika"
    assert len(partial_body["warnings"]) == 1


def test_student_login_rate_limiting(client, monkeypatch):
    monkeypatch.setenv("STUDENT_LOGIN_RATE_LIMIT_PER_MINUTE", "2")
    from app import config

    config.get_settings.cache_clear()
    student_login_limiter.reset()

    client.post("/api/student/login", json={"email": "a@example.com"})
    client.post("/api/student/login", json={"email": "b@example.com"})
    r3 = client.post("/api/student/login", json={"email": "c@example.com"})
    assert r3.status_code == 429


def test_unified_portal_login_flow(client):
    sheets = {
        "DEEPIKA_SHEET_1234567890": [
            ["Name", "Email"],
            ["Priya", "priya@gmail.com"],
        ],
        "DIVYA_SHEET_9876543210": [
            ["Name", "Email"],
            ["Karthik", "karthik@gmail.com"],
        ],
    }
    configure_both_admins(client, sheets)

    # Admin email first step -> prompts for password
    step1 = client.post("/api/portal/login", json={"email": "  DEEPIKADP1830@GMAIL.COM  "})
    assert step1.status_code == 200
    assert step1.json()["status"] == "password_required"

    # Admin wrong password -> 401
    bad_pw = client.post(
        "/api/portal/login",
        json={"email": "deepikadp1830@gmail.com", "password": "wrong"},
    )
    assert bad_pw.status_code == 401

    # Admin valid password -> authenticated admin
    ok_admin = client.post(
        "/api/portal/login",
        json={"email": "deepikadp1830@gmail.com", "password": "0221"},
    )
    assert ok_admin.status_code == 200
    assert ok_admin.json()["status"] == "authenticated"
    assert ok_admin.json()["role"] == "admin"
    assert ok_admin.json()["admin"]["name"] == "Deepika"

    # Student email -> authenticated directly without password
    ok_student = client.post("/api/portal/login", json={"email": "priya@gmail.com"})
    assert ok_student.status_code == 200
    assert ok_student.json()["status"] == "authenticated"
    assert ok_student.json()["role"] == "student"
    assert ok_student.json()["certificates"][0]["issued_by"] == "Deepika"

    # Unknown email -> 404
    unknown = client.post("/api/portal/login", json={"email": "nobody@gmail.com"})
    assert unknown.status_code == 404


def test_public_csv_fallback_when_no_service_account(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    from app import config, google_sheets

    config.get_settings.cache_clear()
    google_sheets.set_sheet_fetcher(None)

    class FakeResp:
        def __init__(self, status_code, content, content_type, url):
            self.status_code = status_code
            self.content = content
            self.headers = {"content-type": content_type}
            self.url = url

    # 1) Public link-shared CSV works without service account JSON
    monkeypatch.setattr(
        google_sheets.httpx,
        "get",
        lambda url, **_kwargs: FakeResp(
            200,
            b"Name,Email\nArun Kumar,arun@gmail.com\nPriya,priya@gmail.com\n",
            "text/csv; charset=utf-8",
            url,
        ),
    )

    deepika_token, _ = login_admin(client, "deepikadp1830@gmail.com")
    res_ok = client.post(
        "/api/admin/sheet/test",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "spreadsheet_url_or_id": "https://docs.google.com/spreadsheets/d/PUBLIC_SHEET_123456789/edit#gid=0"
        },
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["connected"] is True
    assert res_ok.json()["valid_count"] == 2

    # 2) Private sheet redirecting to HTML login page gives clear actionable error
    monkeypatch.setattr(
        google_sheets.httpx,
        "get",
        lambda _url, **_kwargs: FakeResp(
            200,
            b"<html>Sign in</html>",
            "text/html; charset=utf-8",
            "https://accounts.google.com/ServiceLogin",
        ),
    )
    res_priv = client.post(
        "/api/admin/sheet/test",
        headers={"Authorization": f"Bearer {deepika_token}"},
        json={
            "spreadsheet_url_or_id": "https://docs.google.com/spreadsheets/d/PRIVATE_SHEET_123456789/edit"
        },
    )
    assert res_priv.status_code == 200
    assert res_priv.json()["connected"] is False
    assert "Anyone with the link" in res_priv.json()["error_message"]


def test_unified_portal_dual_vs_single_and_cache_miss_refresh(client, monkeypatch):
    monkeypatch.setenv("SHEETS_CACHE_TTL_SECONDS", "60")
    from app import config

    config.get_settings.cache_clear()

    sheets = {
        "DEEPIKA_SHEET_1234567890": [
            ["Participant Name", "Mail ID"],
            ["Arun Kumar", "arun@gmail.com"],
            ["Priya", "priya@gmail.com"],
        ],
        "DIVYA_SHEET_9876543210": [
            ["Name", "Email"],
            ["Arun K", "arun@gmail.com"],
            ["Karthik", "karthik@gmail.com"],
        ],
    }
    configure_both_admins(client, sheets)

    # 1) Email in BOTH sheets -> returns BOTH certificates via unified portal login
    both = client.post("/api/portal/login", json={"email": "arun@gmail.com"})
    assert both.status_code == 200
    both_data = both.json()
    assert both_data["role"] == "student"
    assert len(both_data["certificates"]) == 2
    assert [c["issued_by"] for c in both_data["certificates"]] == ["Deepika", "Divya"]

    headers = {"Authorization": f"Bearer {both_data['access_token']}"}
    certs_get = client.get("/api/student/certificates", headers=headers)
    assert certs_get.status_code == 200
    assert len(certs_get.json()["certificates"]) == 2

    zip_res = client.get("/api/student/certificates/download-all", headers=headers)
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        assert len(zf.namelist()) == 2

    # 2) Email in ONLY ONE sheet -> returns ONLY that certificate
    only_divya = client.post("/api/portal/login", json={"email": "karthik@gmail.com"})
    assert only_divya.status_code == 200
    assert len(only_divya.json()["certificates"]) == 1
    assert only_divya.json()["certificates"][0]["issued_by"] == "Divya"

    # 3) Newly added email in live sheet while cache TTL=60s still works immediately via cache-miss live refresh
    sheets["DEEPIKA_SHEET_1234567890"].append(["Karthik", "karthik@gmail.com"])
    now_both = client.post("/api/portal/login", json={"email": "karthik@gmail.com"})
    assert now_both.status_code == 200
    assert [c["issued_by"] for c in now_both.json()["certificates"]] == ["Deepika", "Divya"]

