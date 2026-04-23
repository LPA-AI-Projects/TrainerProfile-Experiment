"""
Download and upload Zoho CRM files using OAuth2.
"""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from ..config import get_settings

logger = logging.getLogger("trainer_profile.zoho")

_TOKEN_CACHE: dict[str, object] = {"access_token": "", "expires_at": 0.0}


def _crm_api_host(dc: str) -> str:
    dc = (dc or "com").strip().lower().lstrip(".")
    if dc == "com":
        return "https://www.zohoapis.com"
    return f"https://www.zohoapis.{dc}"


def _accounts_host(dc: str) -> str:
    dc = (dc or "com").strip().lower().lstrip(".")
    if dc == "com":
        return "https://accounts.zoho.com"
    return f"https://accounts.zoho.{dc}"


def _requests_module():
    try:
        import requests
    except ModuleNotFoundError as exc:
        raise RuntimeError("Missing dependency 'requests'. Install backend requirements first.") from exc
    return requests


def _get_access_token() -> str:
    requests = _requests_module()

    settings = get_settings()
    static = (settings.zoho_access_token or "").strip()
    if static and not settings.zoho_refresh_token:
        return static

    cid = (settings.zoho_client_id or "").strip()
    csec = (settings.zoho_client_secret or "").strip()
    refresh = (settings.zoho_refresh_token or "").strip()

    if refresh and cid and csec:
        now = time.time()
        cached = str(_TOKEN_CACHE.get("access_token") or "")
        exp = float(_TOKEN_CACHE.get("expires_at") or 0.0)
        if cached and now < exp - 120:
            return cached

        url = f"{_accounts_host(settings.zoho_dc)}/oauth/v2/token"
        resp = requests.post(
            url,
            data={
                "refresh_token": refresh,
                "client_id": cid,
                "client_secret": csec,
                "grant_type": "refresh_token",
            },
            timeout=60,
        )
        if not resp.ok:
            logger.error("Zoho token refresh failed status=%s body=%s", resp.status_code, resp.text[:500])
        resp.raise_for_status()
        data = resp.json()
        token = str(data.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("Zoho token response missing access_token")
        expires_in = int(data.get("expires_in") or 3600)
        _TOKEN_CACHE["access_token"] = token
        _TOKEN_CACHE["expires_at"] = now + max(60, expires_in)
        logger.info("Zoho access token refreshed expires_in=%s", expires_in)
        return token

    if static:
        return static

    raise RuntimeError(
        "Zoho is not configured: set ZOHO_ACCESS_TOKEN, or set "
        "ZOHO_CLIENT_ID + ZOHO_CLIENT_SECRET + ZOHO_REFRESH_TOKEN "
        "(optional ZOHO_DC, default com)."
    )


def download_zoho_file_to_path(file_id: str, dest_dir: Path, *, prefix: str = "zoho_file") -> Path:
    """
    Download a Zoho CRM file by id (`GET /crm/v2/files?id=...`) and save it under dest_dir.
    """
    file_id = (file_id or "").strip()
    if not file_id:
        raise ValueError("Zoho file id is empty")

    requests = _requests_module()
    settings = get_settings()
    token = _get_access_token()
    base = _crm_api_host(settings.zoho_dc)
    url = f"{base}/crm/v2/files"
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}
    resp = requests.get(url, headers=headers, params={"id": file_id}, timeout=120)
    if not resp.ok:
        logger.error(
            "Zoho file download failed id=%s status=%s body=%s",
            file_id,
            resp.status_code,
            (resp.text or "")[:800],
        )
    resp.raise_for_status()

    dest_dir = dest_dir.resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    ext = ".bin"
    if "pdf" in ctype:
        ext = ".pdf"
    elif "msword" in ctype or "wordprocessingml" in ctype:
        ext = ".docx"
    elif "plain" in ctype:
        ext = ".txt"

    out = dest_dir / f"{prefix}_{file_id}_{uuid.uuid4().hex[:10]}{ext}"
    out.write_bytes(resp.content)
    logger.info("Zoho file downloaded file_id=%s bytes=%s path=%s", file_id, len(resp.content), out)
    return out


def download_crm_file_to_path(file_id: str, dest_dir: Path) -> Path:
    """
    Backward-compatible wrapper for CV file download.
    """
    return download_zoho_file_to_path(file_id, dest_dir, prefix="zoho_cv")


def upload_attachment_to_record(*, module_api_name: str, record_id: str, file_path: Path) -> dict:
    """
    Upload a PDF as an attachment to the given Zoho record.
    Endpoint: POST /crm/v8/{module}/{record_id}/Attachments
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"PDF file not found for Zoho attachment upload: {file_path}")

    requests = _requests_module()
    settings = get_settings()
    token = _get_access_token()
    base = _crm_api_host(settings.zoho_dc)
    url = f"{base}/crm/v8/{module_api_name}/{record_id}/Attachments"
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}

    with file_path.open("rb") as fh:
        resp = requests.post(
            url,
            headers=headers,
            files={"file": (file_path.name, fh, "application/pdf")},
            timeout=120,
        )

    if not resp.ok:
        logger.error(
            "Zoho attachment upload failed module=%s record=%s status=%s body=%s",
            module_api_name,
            record_id,
            resp.status_code,
            (resp.text or "")[:800],
        )
    resp.raise_for_status()

    payload = resp.json()
    details = ((payload.get("data") or [{}])[0] or {}).get("details") or {}
    attachment_id = str(details.get("id") or "").strip()
    if not attachment_id:
        raise RuntimeError("Zoho attachment upload response missing attachment id.")

    logger.info(
        "Zoho attachment uploaded module=%s record=%s attachment_id=%s",
        module_api_name,
        record_id,
        attachment_id,
    )
    return {"attachment_id": attachment_id}


def upload_file_to_zfs(*, file_path: Path) -> dict:
    """
    Upload a PDF to Zoho Files (ZFS) and return encrypted file id.
    Endpoint: POST /crm/v8/files
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"PDF file not found for Zoho file upload: {file_path}")

    requests = _requests_module()
    settings = get_settings()
    token = _get_access_token()
    base = _crm_api_host(settings.zoho_dc)
    url = f"{base}/crm/v8/files"
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}

    with file_path.open("rb") as fh:
        resp = requests.post(
            url,
            headers=headers,
            files={"file": (file_path.name, fh, "application/pdf")},
            timeout=120,
        )

    if not resp.ok:
        logger.error(
            "Zoho ZFS upload failed status=%s body=%s",
            resp.status_code,
            (resp.text or "")[:800],
        )
    resp.raise_for_status()

    payload = resp.json()
    details = ((payload.get("data") or [{}])[0] or {}).get("details") or {}
    file_id = str(details.get("id") or "").strip()
    if not file_id:
        raise RuntimeError("Zoho files upload response missing encrypted file id.")

    logger.info("Zoho file uploaded to ZFS file_id=%s", file_id)
    return {"file_id": file_id}


def update_record_file_field(
    *,
    module_api_name: str,
    record_id: str,
    field_api_name: str,
    file_id: str,
) -> dict:
    """
    Update a Zoho CRM file-upload field with the encrypted ZFS file id.
    Endpoint: PUT /crm/v8/{module}/{record_id}
    """
    requests = _requests_module()
    settings = get_settings()
    token = _get_access_token()
    base = _crm_api_host(settings.zoho_dc)
    url = f"{base}/crm/v8/{module_api_name}/{record_id}"
    headers = {"Authorization": f"Zoho-oauthtoken {token}"}
    body = {
        "data": [
            {
                field_api_name: [
                    {"File_Id__s": file_id},
                ]
            }
        ]
    }

    resp = requests.put(url, headers=headers, json=body, timeout=120)
    if not resp.ok:
        logger.error(
            "Zoho record file field update failed module=%s record=%s field=%s status=%s body=%s",
            module_api_name,
            record_id,
            field_api_name,
            resp.status_code,
            (resp.text or "")[:800],
        )
    resp.raise_for_status()

    payload = resp.json()
    entry = (payload.get("data") or [{}])[0] or {}
    status = str(entry.get("status") or "").lower()
    code = str(entry.get("code") or "")
    if status != "success" and code.upper() != "SUCCESS":
        message = str(entry.get("message") or "Unknown Zoho file-field update error")
        raise RuntimeError(f"Zoho record file field update failed: {message}")

    logger.info(
        "Zoho record file field updated module=%s record=%s field=%s",
        module_api_name,
        record_id,
        field_api_name,
    )
    return {"status": "success"}
