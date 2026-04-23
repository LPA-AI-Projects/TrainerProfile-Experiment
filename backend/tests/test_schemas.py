import unittest

from pydantic import ValidationError

from app.schemas import GenerateProfileRequest


class GenerateProfileRequestValidationTests(unittest.TestCase):
    def test_legacy_request_is_still_valid(self):
        req = GenerateProfileRequest(
            zoho_record_id="ZOHO-1",
            cv_path="C:/data/cv.pdf",
        )
        self.assertEqual(req.zoho_record_id, "ZOHO-1")
        self.assertEqual(req.course_outline_zoho_ids, [])
        self.assertIsNone(req.zoho_module)
        self.assertIsNone(req.zoho_pdf_field_api_name)

    def test_upload_flow_requires_module_and_field(self):
        with self.assertRaises(ValidationError):
            GenerateProfileRequest(
                zoho_record_id="ZOHO-1",
                cv_path="C:/data/cv.pdf",
                zoho_module="Leads",
            )
        with self.assertRaises(ValidationError):
            GenerateProfileRequest(
                zoho_record_id="ZOHO-1",
                cv_path="C:/data/cv.pdf",
                zoho_pdf_field_api_name="Generated_PDF",
            )

    def test_outline_zoho_ids_are_normalized(self):
        req = GenerateProfileRequest(
            zoho_record_id="ZOHO-1",
            cv_path="C:/data/cv.pdf",
            course_outline_zoho_ids=[" 1001 ", "", "1002", "   "],
        )
        self.assertEqual(req.course_outline_zoho_ids, ["1001", "1002"])


if __name__ == "__main__":
    unittest.main()
