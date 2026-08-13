#!/usr/bin/env python3
"""Download Facebook photo/video assets immediately after an authorised Apify task.

This program deliberately does not log in to Facebook or revisit post pages. It only
uses the short-lived CDN URLs returned in the Apify dataset created by an authorised
scrape. This keeps recovery of expired URLs out of the workflow.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


API_BASE = "https://api.apify.com/v2"


def request_json(url: str, *, method: str = "GET", token: str | None = None) -> Any:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, method=method, headers=headers)
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def start_task_and_get_dataset(token: str, task_id: str) -> tuple[list[dict[str, Any]], str]:
    escaped_task = quote(task_id, safe="~")
    run = request_json(f"{API_BASE}/actor-tasks/{escaped_task}/runs", method="POST", token=token)["data"]
    run_id = run["id"]
    print(f"Started Apify task run {run_id}; waiting for it to finish...", file=sys.stderr)
    while run["status"] in {"READY", "RUNNING"}:
        time.sleep(10)
        run = request_json(f"{API_BASE}/actor-runs/{run_id}", token=token)["data"]
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify run {run_id} ended with status {run['status']}")
    dataset_id = run["defaultDatasetId"]
    items = request_json(f"{API_BASE}/datasets/{dataset_id}/items?format=json&clean=true", token=token)
    return items, run_id


def walk(value: Any, path: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    if isinstance(value, dict):
        yield path, value
        for key, child in value.items():
            yield from walk(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")


def video_candidates(post: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any], str]]:
    """Find direct progressive MP4s, preferring HD to SD."""
    for path, value in walk(post):
        fields = value.get("videoDeliveryLegacyFields")
        if not isinstance(fields, dict):
            continue
        url = fields.get("browser_native_hd_url") or fields.get("browser_native_sd_url")
        if isinstance(url, str) and url.startswith("https://"):
            yield path, value, url


def photo_candidates(post: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any], str]]:
    """Select actual Photo attachments; excludes Generic/link-preview images."""
    for path, value in walk(post.get("attachments", []), "attachments"):
        if value.get("__typename") != "Photo":
            continue
        image = value.get("image")
        url = image.get("uri") if isinstance(image, dict) else None
        if isinstance(url, str) and url.startswith("https://"):
            yield path, value, url


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value)[:100].strip("._") or "asset"


def download(url: str, destination: Path, dry_run: bool) -> tuple[bool, str | None]:
    if dry_run:
        return True, "dry-run"
    try:
        request = Request(url, headers={"User-Agent": "Authorised Facebook media downloader/1.0"})
        with urlopen(request, timeout=90) as response, destination.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if destination.stat().st_size == 0:
            destination.unlink(missing_ok=True)
            return False, "empty response"
        return True, None
    except HTTPError as error:
        return False, f"HTTP {error.code}"
    except URLError as error:
        return False, f"network error: {error.reason}"


def verify_mp4(path: Path) -> tuple[bool, str | None]:
    if not path.is_file() or path.stat().st_size == 0:
        return False, "file missing or empty"
    with path.open("rb") as source:
        header = source.read(16)
    if b"ftyp" not in header:
        return False, "not a recognised MP4 container"
    return True, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset", type=Path, help="Existing Apify JSON dataset")
    source.add_argument("--apify-task", help="Apify task ID; starts a fresh task run")
    parser.add_argument("--output", type=Path, required=True, help="Directory for media and manifest")
    parser.add_argument("--dry-run", action="store_true", help="Create a manifest without downloading")
    parser.add_argument("--reconcile", action="store_true", help="Verify existing downloaded videos without network access")
    parser.add_argument("--include-photos", action="store_true", help="Download ordinary Photo attachments too")
    args = parser.parse_args()

    run_id: str | None = None
    if args.dataset:
        posts = json.loads(args.dataset.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("APIFY_API_TOKEN")
        if not token:
            parser.error("APIFY_API_TOKEN must be set when --apify-task is used")
        posts, run_id = start_task_and_get_dataset(token, args.apify_task)

    if not isinstance(posts, list):
        raise ValueError("Dataset must be a JSON array of post objects")
    video_dir, photo_dir = args.output / "videos", args.output / "images"
    if not args.dry_run:
        video_dir.mkdir(parents=True, exist_ok=True)
        if args.include_photos:
            photo_dir.mkdir(parents=True, exist_ok=True)

    assets: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for post in posts:
        post_id = str(post.get("id") or post.get("legacyId") or "unknown-post")
        for path, item, url in video_candidates(post):
            if url in seen_urls:
                continue
            seen_urls.add(url)
            video_id = str(item.get("videoId") or item.get("id") or len(assets))
            filename = f"{safe_name(post_id)}_{safe_name(video_id)}.mp4"
            destination = video_dir / filename
            ok, error = verify_mp4(destination) if args.reconcile else download(url, destination, args.dry_run)
            assets.append({"type": "video", "post_id": post_id, "post_url": post.get("url"), "video_id": video_id,
                           "source_path": path, "filename": f"videos/{filename}", "status": "downloaded" if ok else "failed",
                           "error": error})
        if args.include_photos:
            for path, item, url in photo_candidates(post):
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                photo_id = str(item.get("id") or len(assets))
                filename = f"{safe_name(post_id)}_{safe_name(photo_id)}.jpg"
                ok, error = download(url, photo_dir / filename, args.dry_run)
                assets.append({"type": "photo", "post_id": post_id, "post_url": post.get("url"), "photo_id": photo_id,
                               "source_path": path, "filename": f"images/{filename}", "status": "downloaded" if ok else "failed",
                               "error": error})

    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {"apify_run_id": run_id, "post_count": len(posts), "assets": assets,
                "summary": {"downloaded": sum(a["status"] == "downloaded" for a in assets),
                            "failed": sum(a["status"] == "failed" for a in assets)}}
    (args.output / "media_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest["summary"]))
    return 0 if not manifest["summary"]["failed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
