"""Google Drive access via a service account.

The Action expects GOOGLE_SERVICE_ACCOUNT_JSON (the full JSON key) and
DRIVE_FOLDER_ID. Share the target Drive folder with the service account's
client_email (viewer is enough) for reads to work.
"""

from __future__ import annotations

import io
import json
import os
from dataclasses import dataclass

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


@dataclass
class DriveFile:
    id: str
    name: str
    modified_time: str


def _client():
    raw = os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
    info = json.loads(raw)
    creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def list_pdfs(folder_id: str) -> list[DriveFile]:
    svc = _client()
    files: list[DriveFile] = []
    page_token = None
    query = (
        f"'{folder_id}' in parents and trashed = false "
        "and mimeType = 'application/pdf'"
    )
    while True:
        resp = (
            svc.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, modifiedTime)",
                pageToken=page_token,
                pageSize=1000,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        for f in resp.get("files", []):
            files.append(DriveFile(id=f["id"], name=f["name"], modified_time=f["modifiedTime"]))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    files.sort(key=lambda f: (f.modified_time, f.name))
    return files


def download_pdf(file_id: str, dest_path: str) -> None:
    svc = _client()
    request = svc.files().get_media(fileId=file_id, supportsAllDrives=True)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    with open(dest_path, "wb") as fh:
        fh.write(buf.getvalue())
