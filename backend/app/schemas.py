from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class GenerateProfileRequest(BaseModel):
    zoho_record_id: str = Field(min_length=1, max_length=128)
    # Zoho CRM attachment / file id (webhook payload); downloaded server-side.
    cv: str | None = Field(default=None, max_length=256)
    # Local filesystem path (dev / non-Zoho callers).
    cv_path: str | None = Field(default=None)
    course_outline_paths: list[str] = Field(default_factory=list)
    # Zoho CRM file ids for course outline documents.
    course_outline_zoho_ids: list[str] = Field(default_factory=list, max_length=50)
    # Required when Zoho PDF upload workflow is enabled.
    zoho_module: str | None = Field(default=None, max_length=128)
    # API name of Zoho file-upload field that receives uploaded PDF file id.
    zoho_pdf_field_api_name: str | None = Field(default=None, max_length=128)
    provider: Literal["openai", "anthropic"] | None = None
    model_name: str | None = None
    prompt_version: str = "v1"

    @field_validator("course_outline_paths")
    @classmethod
    def validate_outline_paths(cls, value: list[str]) -> list[str]:
        return [v for v in value if v and v.strip()]

    @field_validator("course_outline_zoho_ids")
    @classmethod
    def validate_outline_zoho_ids(cls, value: list[str]) -> list[str]:
        return [str(v).strip() for v in value if str(v).strip()]

    @model_validator(mode="after")
    def require_cv_source(self) -> "GenerateProfileRequest":
        has_zoho = bool(self.cv and self.cv.strip())
        has_local = bool(self.cv_path and self.cv_path.strip())
        if not has_zoho and not has_local:
            raise ValueError("Provide either 'cv' (Zoho CRM file id) or 'cv_path' (local file path).")
        if has_zoho and has_local:
            raise ValueError("Provide only one of 'cv' or 'cv_path', not both.")

        has_upload_flow = bool(
            (self.zoho_module and self.zoho_module.strip())
            or (self.zoho_pdf_field_api_name and self.zoho_pdf_field_api_name.strip())
        )
        if has_upload_flow:
            if not (self.zoho_module and self.zoho_module.strip()):
                raise ValueError("Provide 'zoho_module' when Zoho PDF upload flow is enabled.")
            if not (self.zoho_pdf_field_api_name and self.zoho_pdf_field_api_name.strip()):
                raise ValueError("Provide 'zoho_pdf_field_api_name' when Zoho PDF upload flow is enabled.")
        return self


class GeneratedProfilePayload(BaseModel):
    professional_titles: list[str] = Field(default_factory=list)
    profile: str = ""
    programs_trained: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    professional_experience: list[str] = Field(default_factory=list)
    core_competencies: list[str] = Field(default_factory=list)
    certificates: list[str] = Field(default_factory=list)
    awards_and_recognitions: list[str] = Field(default_factory=list)
    board_experience: list[str] = Field(default_factory=list)
    training_delivered: list[str] = Field(default_factory=list)
    key_skills: list[str] = Field(default_factory=list)


class ProfileExportLinks(BaseModel):
    """Convenience links to open the HTML template and print/export a PDF in the browser."""

    trainer_profile_ui: str
    trainer_profile_print: str
    trainer_profile_pdf: str
    pdf_url: str
    job_json: str
    note: str = (
        "`pdf_url` is the stable public URL to the saved PDF file under `/pdfs/`. "
        "`trainer_profile_pdf` is the API render endpoint (also works). "
        "`trainer_profile_print` supports browser print-to-PDF."
    )


class ZohoAttachmentUploadResult(BaseModel):
    status: Literal["success", "failed", "skipped"]
    attachment_id: str | None = None
    error: str | None = None
    retryable: bool = False


class ZohoFileUploadResult(BaseModel):
    status: Literal["success", "failed", "skipped"]
    file_id: str | None = None
    error: str | None = None
    retryable: bool = False


class ZohoFieldUpdateResult(BaseModel):
    status: Literal["success", "failed", "skipped"]
    error: str | None = None
    retryable: bool = False


class ZohoUploadResult(BaseModel):
    module: str
    target_field: str
    attachment: ZohoAttachmentUploadResult
    file_upload: ZohoFileUploadResult
    field_update: ZohoFieldUpdateResult
    partial_failure: bool = False
    retryable_errors: list[str] = Field(default_factory=list)


class GenerateProfileResponse(BaseModel):
    """Minimal webhook-friendly payload from POST /api/v1/profiles/generate."""

    status: str
    zoho_record_id: str
    pdf_url: str
    generated_profile: GeneratedProfilePayload
    zoho_upload: ZohoUploadResult | None = None


class JobStatusResponse(BaseModel):
    id: str
    status: str
    zoho_record_id: str
    provider: str
    model_name: str
    cv_path: str
    course_outline_paths: list[str]
    course_outline_zoho_ids: list[str] = Field(default_factory=list)
    generated_profile: GeneratedProfilePayload | None = None
    pdf_url: str | None = None
    export: ProfileExportLinks | None = None
    error_message: str | None = None
    pdf_generation_error: str | None = None
    zoho_upload: ZohoUploadResult | None = None
    created_at: datetime
    updated_at: datetime
