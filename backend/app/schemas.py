from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AdminProfile(BaseModel):
    id: int
    name: str
    email: EmailStr

    model_config = {"from_attributes": True}


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin: AdminProfile


class AdminConfigResponse(BaseModel):
    admin_id: int
    admin_name: str
    admin_email: EmailStr
    spreadsheet_url: Optional[str] = None
    spreadsheet_id: Optional[str] = None
    worksheet_name: Optional[str] = None
    has_template: bool
    template_path: Optional[str] = None
    template_mime_type: Optional[str] = None
    template_width: Optional[int] = None
    template_height: Optional[int] = None
    name_position_x: float
    name_position_y: float
    name_box_width: float
    font_size: int
    font_family: str
    font_weight: Literal["normal", "bold"]
    font_color: str
    text_alignment: Literal["left", "center", "right"]
    configuration_status: Literal["draft", "published"]
    updated_at: datetime


class SheetConfigUpdateRequest(BaseModel):
    spreadsheet_url_or_id: str = Field(min_length=1, max_length=1000)
    worksheet_name: Optional[str] = Field(default=None, max_length=255)


class EditorConfigSaveRequest(BaseModel):
    spreadsheet_url_or_id: Optional[str] = Field(default=None, max_length=1000)
    worksheet_name: Optional[str] = Field(default=None, max_length=255)
    name_position_x: float = Field(ge=0)
    name_position_y: float = Field(ge=0)
    name_box_width: float = Field(gt=10)
    font_size: int = Field(ge=8, le=300)
    font_family: str = Field(min_length=1, max_length=100)
    font_weight: Literal["normal", "bold"] = "bold"
    font_color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    text_alignment: Literal["left", "center", "right"] = "center"
    publish: bool = True

    @field_validator("font_color")
    @classmethod
    def normalize_color(cls, v: str) -> str:
        return v.lower()


class TestCertificateRequest(BaseModel):
    sample_name: str = Field(min_length=1, max_length=120)
    name_position_x: Optional[float] = Field(default=None, ge=0)
    name_position_y: Optional[float] = Field(default=None, ge=0)
    name_box_width: Optional[float] = Field(default=None, gt=10)
    font_size: Optional[int] = Field(default=None, ge=8, le=300)
    font_family: Optional[str] = Field(default=None, min_length=1, max_length=100)
    font_weight: Optional[Literal["normal", "bold"]] = None
    font_color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    text_alignment: Optional[Literal["left", "center", "right"]] = None


class StudentRecord(BaseModel):
    row_number: int
    name: str
    email: str


class InvalidStudentRecord(BaseModel):
    row_number: int
    name: str
    email: str
    reason: str


class DuplicateStudentRecord(BaseModel):
    row_number: int
    name: str
    email: str
    first_row: int


class SheetSyncResponse(BaseModel):
    connected: bool
    spreadsheet_id: Optional[str] = None
    spreadsheet_title: Optional[str] = None
    worksheet_name: Optional[str] = None
    available_worksheets: list[str] = Field(default_factory=list)
    total_rows_read: int = 0
    valid_count: int = 0
    invalid_count: int = 0
    duplicate_count: int = 0
    valid_records: list[StudentRecord] = Field(default_factory=list)
    invalid_records: list[InvalidStudentRecord] = Field(default_factory=list)
    duplicate_records: list[DuplicateStudentRecord] = Field(default_factory=list)
    from_cache: bool = False
    last_synced_at: Optional[datetime] = None
    error_message: Optional[str] = None


class StudentLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class PortalLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: Optional[str] = Field(default=None, max_length=128)


class AvailableCertificateItem(BaseModel):
    admin_id: int
    issued_by: str
    student_name: str
    template_width: int
    template_height: int
    filename: str


class StudentLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    student_email: str
    display_name: str
    certificates: list[AvailableCertificateItem]
    warnings: list[str] = Field(default_factory=list)


class StudentCertificatesResponse(BaseModel):
    student_email: str
    display_name: str
    certificates: list[AvailableCertificateItem]
    warnings: list[str] = Field(default_factory=list)
