import os
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from app.database import Base  # noqa: E402
from app.schemas import GenerateProfileRequest  # noqa: E402
from app.services.profile_service import generate_and_store_profile  # noqa: E402


def _sample_llm_payload() -> dict:
    return {
        "professional_titles": ["Corporate Trainer"],
        "profile": "John Trainer is an experienced facilitator.",
        "programs_trained": [],
        "training_delivered": [],
        "education": [],
        "professional_experience": [],
        "core_competencies": [],
        "certificates": [],
        "awards_and_recognitions": [],
        "board_experience": [],
        "key_skills": [],
    }


class ProfileServiceFlowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False)

    def tearDown(self):
        self.engine.dispose()

    def test_full_success_upload_flow(self):
        payload = GenerateProfileRequest(
            zoho_record_id="ZOHO-1001",
            cv_path="C:/data/cv.pdf",
            zoho_module="Leads",
            zoho_pdf_field_api_name="Generated_PDF",
        )
        db = self.SessionLocal()
        try:
            with patch(
                "app.services.profile_service.read_text_from_path",
                return_value="Sample CV body",
            ), patch(
                "app.services.profile_service.generate_profile_json",
                return_value=(_sample_llm_payload(), "openai", "{}"),
            ), patch(
                "app.services.profile_service.ensure_job_pdf_on_disk",
                return_value=Path("C:/tmp/generated.pdf"),
            ), patch(
                "app.services.profile_service.upload_attachment_to_record",
                return_value={"attachment_id": "ATT-1"},
            ), patch(
                "app.services.profile_service.upload_file_to_zfs",
                return_value={"file_id": "FILE-1"},
            ), patch(
                "app.services.profile_service.update_record_file_field",
                return_value={"status": "success"},
            ):
                job = generate_and_store_profile(payload, db, public_base_url="http://127.0.0.1:8000")

            self.assertEqual(job.status, "completed")
            self.assertFalse(job.zoho_upload_result["partial_failure"])
            self.assertEqual(job.zoho_upload_result["attachment"]["status"], "success")
            self.assertEqual(job.zoho_upload_result["file_upload"]["status"], "success")
            self.assertEqual(job.zoho_upload_result["field_update"]["status"], "success")
        finally:
            db.close()

    def test_partial_success_when_field_update_fails(self):
        payload = GenerateProfileRequest(
            zoho_record_id="ZOHO-1002",
            cv_path="C:/data/cv.pdf",
            zoho_module="Leads",
            zoho_pdf_field_api_name="Generated_PDF",
        )
        db = self.SessionLocal()
        try:
            with patch(
                "app.services.profile_service.read_text_from_path",
                return_value="Sample CV body",
            ), patch(
                "app.services.profile_service.generate_profile_json",
                return_value=(_sample_llm_payload(), "openai", "{}"),
            ), patch(
                "app.services.profile_service.ensure_job_pdf_on_disk",
                return_value=Path("C:/tmp/generated.pdf"),
            ), patch(
                "app.services.profile_service.upload_attachment_to_record",
                return_value={"attachment_id": "ATT-2"},
            ), patch(
                "app.services.profile_service.upload_file_to_zfs",
                return_value={"file_id": "FILE-2"},
            ), patch(
                "app.services.profile_service.update_record_file_field",
                side_effect=RuntimeError("Field update failed"),
            ):
                job = generate_and_store_profile(payload, db, public_base_url="http://127.0.0.1:8000")

            self.assertEqual(job.status, "completed")
            self.assertTrue(job.zoho_upload_result["partial_failure"])
            self.assertEqual(job.zoho_upload_result["attachment"]["status"], "success")
            self.assertEqual(job.zoho_upload_result["file_upload"]["status"], "success")
            self.assertEqual(job.zoho_upload_result["field_update"]["status"], "failed")
        finally:
            db.close()

    def test_zoho_outline_ids_are_downloaded_and_included(self):
        payload = GenerateProfileRequest(
            zoho_record_id="ZOHO-1003",
            cv_path="C:/data/cv.pdf",
            course_outline_paths=["C:/data/local-outline.txt"],
            course_outline_zoho_ids=["9001", "9002"],
        )
        db = self.SessionLocal()
        try:
            captured: dict[str, list[str]] = {}

            def fake_read(path: str) -> str:
                if "cv.pdf" in path:
                    return "CV"
                return f"OUTLINE::{path}"

            def fake_prompt(cv_text: str, outlines: list[str]) -> str:
                captured["outlines"] = outlines
                return "prompt"

            with patch(
                "app.services.profile_service.read_text_from_path",
                side_effect=fake_read,
            ), patch(
                "app.services.profile_service.download_zoho_file_to_path",
                side_effect=[Path("C:/tmp/outline_1.txt"), Path("C:/tmp/outline_2.txt")],
            ) as mock_download, patch(
                "app.services.profile_service.build_prompt",
                side_effect=fake_prompt,
            ), patch(
                "app.services.profile_service.generate_profile_json",
                return_value=(_sample_llm_payload(), "openai", "{}"),
            ), patch(
                "app.services.profile_service.ensure_job_pdf_on_disk",
                return_value=Path("C:/tmp/generated.pdf"),
            ):
                job = generate_and_store_profile(payload, db, public_base_url="http://127.0.0.1:8000")

            self.assertEqual(mock_download.call_count, 2)
            self.assertEqual(len(captured["outlines"]), 3)
            self.assertEqual(job.status, "completed")
            self.assertIn("zoho://9001", job.course_outline_paths)
            self.assertIn("zoho://9002", job.course_outline_paths)
            self.assertEqual(job.course_outline_zoho_ids, ["9001", "9002"])
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
