"""End-to-end orchestration for one twice-daily Instagram carousel post.

Flow:
  1. List PDFs from the configured Drive folder.
  2. Find the oldest one not yet in state/posted.json.
  3. Download, render cover + page slides, extract text.
  4. Ask Claude for a caption.
  5. Commit + push the rendered JPEGs so GitHub serves raw URLs.
  6. POST caption + image URLs to the Make.com webhook.
  7. Record the post in state/posted.json and commit.

The workflow handles git identity + the second commit for state.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse

import requests

from caption import generate_caption
from drive import download_pdf, list_pdfs
from render import render_pdf
from state import PostRecord, append, load, save


def load_config() -> dict:
    with open("config.json") as fh:
        return json.load(fh)


def slugify(name: str) -> str:
    base = os.path.splitext(os.path.basename(name))[0].lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base or "pdf"


def raw_url(repo: str, branch: str, path: str) -> str:
    encoded = "/".join(urllib.parse.quote(seg) for seg in path.split("/"))
    return f"https://raw.githubusercontent.com/{repo}/{branch}/{encoded}"


def run(cmd: list[str]) -> None:
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def git_commit_and_push(paths: list[str], message: str, branch: str) -> None:
    run(["git", "add", *paths])
    # Nothing to commit? bail quietly.
    status = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        check=False,
    )
    if status.returncode == 0:
        print("No changes to commit.", flush=True)
        return
    run(["git", "commit", "-m", message])
    last_err: Exception | None = None
    for attempt, backoff in enumerate([0, 2, 4, 8, 16]):
        if backoff:
            import time

            time.sleep(backoff)
        try:
            run(["git", "push", "-u", "origin", branch])
            return
        except subprocess.CalledProcessError as exc:
            last_err = exc
            print(f"Push attempt {attempt + 1} failed: {exc}", flush=True)
    raise RuntimeError(f"git push failed after retries: {last_err}")


def pick_next_pdf(folder_id: str):
    files = list_pdfs(folder_id)
    if not files:
        return None
    state = load()
    seen = state.posted_ids
    for f in files:
        if f.id not in seen:
            return f
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Skip webhook + state commit.")
    args = parser.parse_args()

    cfg = load_config()
    folder_id = os.environ["DRIVE_FOLDER_ID"]
    webhook_url = os.environ.get("MAKE_WEBHOOK_URL", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    branch = os.environ.get("GITHUB_REF_NAME", "")

    if not args.dry_run:
        if not webhook_url:
            print("MAKE_WEBHOOK_URL is required unless --dry-run", file=sys.stderr)
            return 2
        if not repo or not branch:
            print("GITHUB_REPOSITORY / GITHUB_REF_NAME required unless --dry-run", file=sys.stderr)
            return 2

    pdf = pick_next_pdf(folder_id)
    if pdf is None:
        print("No unposted PDFs in the Drive folder. Nothing to do.", flush=True)
        return 0

    print(f"Next PDF: {pdf.name} ({pdf.id})", flush=True)

    date_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d-%H%M")
    slug = slugify(pdf.name)
    slides_dir = os.path.join("posted", f"{date_str}-{slug}")
    os.makedirs(slides_dir, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "source.pdf")
        download_pdf(pdf.id, pdf_path)
        result = render_pdf(pdf_path, slides_dir, cfg)

    print(f"Rendered {len(result.slide_paths)} slides. Title: {result.title!r}", flush=True)

    caption = generate_caption(result.title, result.full_text, cfg)
    print("Caption generated:\n" + caption, flush=True)

    caption_path = os.path.join(slides_dir, "caption.txt")
    with open(caption_path, "w") as fh:
        fh.write(caption + "\n")

    if args.dry_run:
        print("Dry run: skipping git push, webhook, state update.", flush=True)
        return 0

    git_commit_and_push([slides_dir], f"post: render carousel for {pdf.name}", branch)

    image_urls = [raw_url(repo, branch, p) for p in result.slide_paths]
    payload = {
        "title": result.title,
        "caption": caption,
        "pdf_name": pdf.name,
        "drive_id": pdf.id,
        "slide_count": len(image_urls),
        "image_urls": image_urls,
        "posted_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    resp = requests.post(webhook_url, json=payload, timeout=60)
    print(f"Webhook {resp.status_code}: {resp.text[:500]}", flush=True)
    resp.raise_for_status()

    state = load()
    append(
        state,
        PostRecord(
            drive_id=pdf.id,
            name=pdf.name,
            posted_at=payload["posted_at"],
            slides_dir=slides_dir,
            slide_count=len(image_urls),
            modified_time=pdf.modified_time,
        ),
    )
    save(state)
    git_commit_and_push(["state/posted.json"], f"state: mark {pdf.name} as posted", branch)
    return 0


if __name__ == "__main__":
    sys.exit(main())
