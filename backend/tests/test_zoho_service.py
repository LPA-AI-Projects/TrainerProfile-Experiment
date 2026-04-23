import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.zoho_service import (
    update_record_file_field,
    upload_attachment_to_record,
    upload_file_to_zfs,
)


class ZohoServiceUploadTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(zoho_dc="com")

    def test_upload_attachment_to_record_returns_attachment_id(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(b"%PDF-1.7 fake")
            pdf_path = Path(f.name)

        try:
            mock_requests = MagicMock()
            mock_resp = MagicMock()
            mock_resp.ok = True
            mock_resp.json.return_value = {"data": [{"details": {"id": "ATT-123"}}]}
            mock_requests.post.return_value = mock_resp

            with patch("app.services.zoho_service.get_settings", return_value=self.settings), patch(
                "app.services.zoho_service._get_access_token", return_value="token"
            ), patch("app.services.zoho_service._requests_module", return_value=mock_requests):
                result = upload_attachment_to_record(
                    module_api_name="Leads",
                    record_id="12345",
                    file_path=pdf_path,
                )

            self.assertEqual(result["attachment_id"], "ATT-123")
            self.assertTrue(mock_requests.post.called)
        finally:
            if pdf_path.exists():
                pdf_path.unlink()

    def test_upload_file_to_zfs_returns_file_id(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(b"%PDF-1.7 fake")
            pdf_path = Path(f.name)

        try:
            mock_requests = MagicMock()
            mock_resp = MagicMock()
            mock_resp.ok = True
            mock_resp.json.return_value = {"data": [{"details": {"id": "FILE-999"}}]}
            mock_requests.post.return_value = mock_resp

            with patch("app.services.zoho_service.get_settings", return_value=self.settings), patch(
                "app.services.zoho_service._get_access_token", return_value="token"
            ), patch("app.services.zoho_service._requests_module", return_value=mock_requests):
                result = upload_file_to_zfs(file_path=pdf_path)

            self.assertEqual(result["file_id"], "FILE-999")
            self.assertTrue(mock_requests.post.called)
        finally:
            if pdf_path.exists():
                pdf_path.unlink()

    def test_update_record_file_field_sends_file_payload(self):
        mock_requests = MagicMock()
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_resp.json.return_value = {"data": [{"status": "success", "code": "SUCCESS"}]}
        mock_requests.put.return_value = mock_resp

        with patch("app.services.zoho_service.get_settings", return_value=self.settings), patch(
            "app.services.zoho_service._get_access_token", return_value="token"
        ), patch("app.services.zoho_service._requests_module", return_value=mock_requests):
            result = update_record_file_field(
                module_api_name="Leads",
                record_id="12345",
                field_api_name="Generated_PDF",
                file_id="FILE-999",
            )

        self.assertEqual(result["status"], "success")
        called_json = mock_requests.put.call_args.kwargs["json"]
        field_payload = called_json["data"][0]["Generated_PDF"][0]["File_Id__s"]
        self.assertEqual(field_payload, "FILE-999")


if __name__ == "__main__":
    unittest.main()
