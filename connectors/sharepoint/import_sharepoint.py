#!/usr/bin/env python3
"""Import a SharePoint / OneDrive document library into LongMem.

Walks a SharePoint site's document library via the Microsoft Graph API and streams
every file into LongMem's async drop endpoint, where the worker extracts text
(docx/pptx/xlsx/pdf/…), embeds it, and makes it searchable. Resumable: a small state
file records each item's id+etag so re-runs only import new or changed files.

Uses only the standard library + httpx (no connector framework, no heavy deps) and the
official Microsoft Graph REST API (MIT-licensed SDK territory) — safe to ship/embed.

Setup (one-time, in your tenant):
  1. Azure portal → Entra ID → App registrations → New registration.
  2. API permissions → Microsoft Graph → Application permissions →
     `Sites.Read.All` + `Files.Read.All` → Grant admin consent.
  3. Certificates & secrets → new client secret.

Run:
  export GRAPH_TENANT_ID=...  GRAPH_CLIENT_ID=...  GRAPH_CLIENT_SECRET=...
  export SHAREPOINT_SITE="https://contoso.sharepoint.com/sites/Marketing"
  export LONGMEM_API_KEY=mv_...   # LONGMEM_BASE_URL defaults to https://longmem.dev
  python import_sharepoint.py --collection sharepoint            # real run
  python import_sharepoint.py --collection sharepoint --dry-run  # list only
"""

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import httpx

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sharepoint-import")


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def get_token(http: httpx.Client, tenant: str, client_id: str, secret: str) -> str:
    """Client-credentials token for app-only Graph access."""
    r = http.post(
        f"{LOGIN}/{tenant}/oauth2/v2.0/token",
        data={
            "client_id": client_id,
            "client_secret": secret,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        },
    )
    r.raise_for_status()
    return r.json()["access_token"]


def resolve_drives(http: httpx.Client, token: str, site_url: str) -> list[str]:
    """Resolve a SharePoint site URL to its document-library drive id(s)."""
    u = urlparse(site_url)
    host, path = u.netloc, u.path.rstrip("/")  # e.g. contoso.sharepoint.com, /sites/Marketing
    r = http.get(f"{GRAPH}/sites/{host}:{path}", headers=_h(token))
    r.raise_for_status()
    site_id = r.json()["id"]
    r = http.get(f"{GRAPH}/sites/{site_id}/drives", headers=_h(token))
    r.raise_for_status()
    return [d["id"] for d in r.json().get("value", [])]


def iter_files(http: httpx.Client, token: str, drive_id: str):
    """Yield every file item under a drive (recurses folders, follows paging)."""
    stack = [f"{GRAPH}/drives/{drive_id}/root/children"]
    while stack:
        url = stack.pop()
        while url:
            r = http.get(url, headers=_h(token))
            r.raise_for_status()
            data = r.json()
            for it in data.get("value", []):
                if "folder" in it:
                    stack.append(f"{GRAPH}/drives/{drive_id}/items/{it['id']}/children")
                elif "file" in it:
                    yield it
            url = data.get("@odata.nextLink")


def download(http: httpx.Client, token: str, item: dict) -> bytes:
    """Download a file item's bytes (prefers the pre-authed download URL)."""
    url = item.get("@microsoft.graph.downloadUrl")
    if url:
        r = http.get(url)  # pre-signed; no auth header needed
    else:
        r = http.get(f"{GRAPH}/drives/{item['parentReference']['driveId']}/items/{item['id']}/content",
                     headers=_h(token), follow_redirects=True)
    r.raise_for_status()
    return r.content


def push_to_longmem(http: httpx.Client, base: str, key: str, collection: str, item: dict, data: bytes) -> bool:
    """POST one file to LongMem's async drop endpoint. Returns True on 2xx."""
    name = item.get("name", "file")
    mime = (item.get("file") or {}).get("mimeType") or "application/octet-stream"
    r = http.post(
        f"{base}/v1/memory/collections/{collection}/drop",
        headers={"Authorization": f"Bearer {key}"},
        files={"files": (name, data, mime)},
        data={"async_ingest": "true"},
        timeout=120,
    )
    return 200 <= r.status_code < 300


# ── state (resume across runs) ────────────────────────────────────────────────

def load_state(path: str) -> dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path: str, state: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser(description="Import a SharePoint library into LongMem.")
    ap.add_argument("--collection", default=os.getenv("LONGMEM_COLLECTION", "sharepoint"))
    ap.add_argument("--max-file-mb", type=float, default=float(os.getenv("MAX_FILE_MB", "10")),
                    help="skip files larger than this (LongMem caps at 10MB by default)")
    ap.add_argument("--concurrency", type=int, default=int(os.getenv("CONCURRENCY", "4")))
    ap.add_argument("--state", default=os.path.expanduser("~/.longmem-sharepoint-state.json"))
    ap.add_argument("--dry-run", action="store_true", help="list files, import nothing")
    args = ap.parse_args()

    cfg = {k: os.getenv(k) for k in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET",
                                     "SHAREPOINT_SITE", "LONGMEM_API_KEY")}
    missing = [k for k, v in cfg.items() if not v]
    if missing:
        log.error("missing env: %s", ", ".join(missing))
        return 2
    base = (os.getenv("LONGMEM_BASE_URL") or "https://longmem.dev").rstrip("/")
    cap = int(args.max_file_mb * 1024 * 1024)
    state = load_state(args.state)

    http = httpx.Client(timeout=60)
    token = get_token(http, cfg["GRAPH_TENANT_ID"], cfg["GRAPH_CLIENT_ID"], cfg["GRAPH_CLIENT_SECRET"])
    drives = resolve_drives(http, token, cfg["SHAREPOINT_SITE"])
    log.info("resolved %d drive(s) for %s", len(drives), cfg["SHAREPOINT_SITE"])

    ok = skipped = failed = toobig = 0

    def handle(item: dict) -> str:
        nonlocal token
        key = item["id"]
        etag = item.get("eTag", "")
        if state.get(key) == etag:
            return "skip"  # unchanged since last run
        if item.get("size", 0) > cap:
            return "toobig"
        if args.dry_run:
            return "dry"
        try:
            data = download(http, token, item)
            if push_to_longmem(http, base, cfg["LONGMEM_API_KEY"], args.collection, item, data):
                state[key] = etag
                return "ok"
            return "fail"
        except Exception as exc:  # noqa: BLE001
            log.warning("failed %s: %s", item.get("name"), type(exc).__name__)
            return "fail"

    for drive_id in drives:
        items = list(iter_files(http, token, drive_id))
        log.info("drive %s: %d file(s)", drive_id[:12], len(items))
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = {pool.submit(handle, it): it for it in items}
            for i, fut in enumerate(as_completed(futures), 1):
                res = fut.result()
                if res == "ok":
                    ok += 1
                elif res == "skip":
                    skipped += 1
                elif res == "toobig":
                    toobig += 1
                    log.info("skip (too big): %s", futures[fut].get("name"))
                elif res == "dry":
                    log.info("would import: %s", futures[fut].get("name"))
                else:
                    failed += 1
                if i % 50 == 0:
                    save_state(args.state, state)
                    log.info("progress: %d/%d (ok=%d skip=%d fail=%d)", i, len(items), ok, skipped, failed)

    save_state(args.state, state)
    log.info("DONE: imported=%d unchanged=%d too_big=%d failed=%d", ok, skipped, toobig, failed)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
