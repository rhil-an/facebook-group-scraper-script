"""Idempotently import Facebook group posts and photos into local album folders.

The file importer accepts an Apify dataset export.  The ``sync`` command also
starts the Apify Actor and consumes its dataset directly, so JSON exports are
not required for normal operation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import requests


GROUPS_ROOT = Path("facebook_groups")
STATE_FILE_NAME = "sync_state.json"
METADATA_LOG_NAME = "metadata.txt"
METADATA_JSONL_NAME = "metadata.jsonl"
APIFY_API_ROOT = "https://api.apify.com/v2"
DEFAULT_ACTOR = "apify/facebook-groups-scraper"

# Facebook photo URLs are signed for a specific path, not a specific edge
# host, so when a regional scontent hostname stops resolving the same path
# usually still downloads fine from another edge.
FALLBACK_CDN_HOSTS = ("scontent-phl2-1.xx.fbcdn.net", "scontent.xx.fbcdn.net")


def sanitize_filename(name: str) -> str:
    name = re.sub(r'[/\\:*?"<>|]', "", (name or "").strip().replace(" ", "_"))
    return name.strip("._") or "unknown_user"


def extract_group_name(facebook_url: str) -> str:
    path_parts = [part for part in urlparse(facebook_url).path.split("/") if part]
    if "groups" in path_parts:
        group_index = path_parts.index("groups")
        if len(path_parts) > group_index + 1:
            return sanitize_filename(path_parts[group_index + 1])
    return sanitize_filename(path_parts[-1] if path_parts else "unknown_group")


def canonical_group_url(facebook_url: str) -> str:
    """Collapse equivalent Facebook group URLs to one state-file identity."""
    group_name = extract_group_name(facebook_url)
    return f"https://www.facebook.com/groups/{group_name}"


def parse_post_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def display_post_time(post_time: datetime | None) -> tuple[str, str]:
    """Return filename and display timestamps in the machine's local timezone."""
    local_time = (post_time or datetime.now(timezone.utc)).astimezone()
    return (
        local_time.strftime("%y%m%d-%H%M"),
        local_time.strftime("%d %b %Y, %I:%M %p %Z"),
    )


def extract_post_id(post: dict[str, Any]) -> str:
    """Use the stable post IDs supplied by current Apify exports first."""
    for field in ("legacyId", "id", "feedbackId"):
        value = post.get(field)
        if value:
            return f"facebook:{value}"
    permalink = post.get("url")
    if permalink:
        return f"url:{permalink.rstrip('/')}"
    user_id = (post.get("user") or {}).get("id", "")
    source = f"{user_id}|{post.get('time', '')}|{post.get('text', '')}"
    return "hash:" + hashlib.sha256(source.encode("utf-8")).hexdigest()


def image_url(attachment: dict[str, Any]) -> str | None:
    for key in ("image", "photo_image"):
        data = attachment.get(key)
        if isinstance(data, dict) and data.get("uri"):
            return data["uri"]
    return attachment.get("thumbnail") or None


def attachment_key(attachment: dict[str, Any], photo_url: str) -> str:
    if attachment.get("id"):
        return f"facebook:{attachment['id']}"
    # CDN query strings expire, so do not use them in a fallback fingerprint.
    stable_url = urlparse(photo_url)._replace(query="").geturl()
    return "urlhash:" + hashlib.sha256(stable_url.encode("utf-8")).hexdigest()


def photo_attachments(post: dict[str, Any]) -> list[dict[str, Any]]:
    """Return actual images, including media belonging to a shared post.

    ``mediaset_token`` records are album links, not image files, and are
    intentionally ignored.
    """
    candidates = list(post.get("attachments") or [])
    shared = post.get("sharedPost") or {}
    candidates.extend(shared.get("media") or [])
    return [
        attachment for attachment in candidates
        if isinstance(attachment, dict)
        and "mediaset_token" not in attachment
        and not is_video_attachment(attachment)
        and image_url(attachment)
    ]


def is_video_attachment(attachment: dict[str, Any]) -> bool:
    """Return whether an attachment is a video rather than its thumbnail."""
    return (
        attachment.get("__typename") == "Video"
        or attachment.get("is_playable") is True
        or bool(attachment.get("videoId"))
        or isinstance(attachment.get("videoDeliveryLegacyFields"), dict)
        or isinstance(attachment.get("video_grid_renderer"), dict)
    )


def walk_objects(value: Any, path: str = "") -> list[tuple[str, dict[str, Any]]]:
    """Yield every object in a GraphQL-shaped Apify post, with its source path."""
    found: list[tuple[str, dict[str, Any]]] = []
    if isinstance(value, dict):
        found.append((path, value))
        for key, child in value.items():
            found.extend(walk_objects(child, f"{path}.{key}" if path else key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(walk_objects(child, f"{path}[{index}]"))
    return found


def video_attachments(post: dict[str, Any]) -> list[tuple[str, dict[str, Any], str]]:
    """Return real MP4 video streams, preferring HD and then SD.

    The scraper may nest a video in an attachment or a shared post, hence the
    recursive walk.  A thumbnail is deliberately not returned as a photo.
    """
    candidates: list[tuple[str, dict[str, Any], str]] = []
    for path, item in walk_objects(post):
        delivery = item.get("videoDeliveryLegacyFields")
        if not isinstance(delivery, dict):
            continue
        source_url = delivery.get("browser_native_hd_url") or delivery.get("browser_native_sd_url")
        if isinstance(source_url, str) and source_url.startswith("https://"):
            candidates.append((path, item, source_url))
    return candidates


def default_state(group_url: str) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "group_url": group_url,
        "checkpoint": None,
        "posts": {},
        "attachments": {},
        "videos": {},
        "failed_downloads": {},
        "last_successful_sync_at": None,
        "last_apify_run_id": None,
    }


def load_state(path: Path, group_url: str) -> dict[str, Any]:
    if not path.exists():
        return default_state(group_url)
    with path.open(encoding="utf-8") as state_file:
        state = json.load(state_file)
    if state.get("group_url") != group_url:
        raise ValueError(f"State file belongs to a different group: {state.get('group_url')}")
    state.setdefault("posts", {})
    state.setdefault("attachments", {})
    state.setdefault("videos", {})
    state.setdefault("failed_downloads", {})
    return state


def save_state(path: Path, state: dict[str, Any]) -> None:
    temporary_path = path.with_suffix(".tmp")
    with temporary_path.open("w", encoding="utf-8") as state_file:
        json.dump(state, state_file, ensure_ascii=False, indent=2)
    for attempt in range(5):
        try:
            temporary_path.replace(path)
            return
        except PermissionError:
            # On Windows, antivirus or the indexer can briefly lock the
            # target file, making the atomic replace fail transiently.
            if attempt == 4:
                raise
            time.sleep(0.2 * (attempt + 1))


def checkpoint_start(group_url: str, lookback_hours: int, output_root: Path) -> str | None:
    """Return a deliberately overlapping Apify lower-bound for a later sync."""
    group_url = canonical_group_url(group_url)
    state_path = output_root / "metadata" / STATE_FILE_NAME
    if not state_path.exists():
        return None
    state = load_state(state_path, group_url)
    checkpoint = state.get("checkpoint") or {}
    created_at = parse_post_time(checkpoint.get("created_at"))
    if not created_at:
        return None
    start = (created_at - timedelta(hours=lookback_hours)).astimezone(timezone.utc)
    # The Actor's input schema rejects "+00:00" offsets; it only accepts
    # ISO timestamps with an optional trailing "Z".
    return start.strftime("%Y-%m-%dT%H:%M:%SZ")


def create_output_folders(output_root: Path) -> tuple[Path, Path, Path]:
    images_folder = output_root / "images"
    videos_folder = output_root / "videos"
    metadata_folder = output_root / "metadata"
    images_folder.mkdir(parents=True, exist_ok=True)
    videos_folder.mkdir(parents=True, exist_ok=True)
    metadata_folder.mkdir(parents=True, exist_ok=True)
    return images_folder, videos_folder, metadata_folder


def choose_filename(images_folder: Path, state: dict[str, Any], base_name: str, post_id: str) -> str:
    candidate = f"{base_name}.jpg"
    known_names = {entry["filename"] for entry in state["attachments"].values()}
    if candidate not in known_names and not (images_folder / candidate).exists():
        return candidate
    safe_post_id = sanitize_filename(post_id.removeprefix("facebook:"))[-18:]
    index = 1
    while True:
        candidate = f"{base_name}-{safe_post_id}-{index}.jpg"
        if candidate not in known_names and not (images_folder / candidate).exists():
            return candidate
        index += 1


def choose_video_filename(videos_folder: Path, state: dict[str, Any], base_name: str, post_id: str) -> str:
    """Use the photo-style readable name while keeping duplicate video names stable."""
    candidate = f"{base_name}.mp4"
    known_names = {entry["filename"] for entry in state["videos"].values()}
    if candidate not in known_names and not (videos_folder / candidate).exists():
        return candidate
    safe_post_id = sanitize_filename(post_id.removeprefix("facebook:"))[-18:]
    index = 1
    while True:
        candidate = f"{base_name}-{safe_post_id}-{index}.mp4"
        if candidate not in known_names and not (videos_folder / candidate).exists():
            return candidate
        index += 1


def fallback_urls(photo_url: str) -> list[str]:
    """Alternative URLs to try when the primary download fails.

    Two recoverable failure modes are covered:

    - Link-preview proxies (``emg1``/``safe_image`` fbcdn URLs) carry signed
      tokens that expire soon after a scrape, but they embed the original
      external image address in their ``url`` query parameter, which can be
      fetched directly.
    - Regional ``scontent`` hostnames sometimes stop resolving; the same
      signed path is retried on the generic fallback edges.
    """
    parsed = urlparse(photo_url)
    candidates: list[str] = []
    original = parse_qs(parsed.query).get("url")
    if original and original[0]:
        candidates.append(original[0])
    host = parsed.hostname or ""
    if "scontent" in host:
        candidates.extend(
            parsed._replace(netloc=edge).geturl()
            for edge in FALLBACK_CDN_HOSTS
            if edge != host
        )
    return candidates


def fetch_photo(photo_url: str, destination: Path, attempts: int) -> str | None:
    """Fetch one URL with retries.  Returns an error message, or None on success."""
    last_error = ""
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(
                photo_url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; FacebookGroupAlbumImporter/1.0)"},
                timeout=30,
            )
            response.raise_for_status()
            destination.write_bytes(response.content)
            return None
        except requests.RequestException as exc:
            last_error = str(exc)
            if attempt < attempts:
                print(f"  [WARN] Download attempt {attempt}/{attempts} failed, retrying: {exc}")
                time.sleep(2 * attempt)
    return last_error


def download_photo(photo_url: str, destination: Path, attempts: int = 3) -> str | None:
    """Download a photo, falling back to alternative sources on failure.

    Returns an error message, or None on success.
    """
    error = fetch_photo(photo_url, destination, attempts)
    if error is None:
        return None
    for candidate in fallback_urls(photo_url):
        print(f"  [INFO] Primary URL failed, trying fallback: {candidate}")
        if fetch_photo(candidate, destination, attempts) is None:
            return None
    print(f"  [ERROR] Could not download {photo_url}: {error}")
    return error


def video_key(video: dict[str, Any], source_url: str) -> str:
    video_id = video.get("videoId") or video.get("id")
    if video_id:
        return f"facebook:{video_id}"
    stable_url = urlparse(source_url)._replace(query="").geturl()
    return "urlhash:" + hashlib.sha256(stable_url.encode("utf-8")).hexdigest()


def download_video(source_url: str, destination: Path, attempts: int = 3) -> str | None:
    """Download a playable MP4 stream without treating its thumbnail as media."""
    return fetch_photo(source_url, destination, attempts)


def write_metadata_block(log: Any, post: dict[str, Any], photo_files: list[str], video_files: list[str], display_time: str) -> None:
    user_name = (post.get("user") or {}).get("name", "unknown")
    post_url = post.get("url") or post.get("facebookUrl", "")
    caption = post.get("text") or "(no caption)"
    log.write("=" * 60 + "\n")
    log.write(f"POST ID     : {extract_post_id(post)}\n")
    log.write(f"Posted by   : {user_name}\n")
    log.write(f"Date & Time : {display_time}\n")
    log.write(f"Post Link   : {post_url}\n\n")
    lines = caption.splitlines() or [caption]
    log.write(f"Caption     : {lines[0]}\n")
    for line in lines[1:]:
        log.write(f"              {line}\n")
    log.write(f"\nPhotos ({len(photo_files)} image{'s' if len(photo_files) != 1 else ''} saved):\n")
    for number, filename in enumerate(photo_files, 1):
        log.write(f"  {number}. {filename}\n")
    if video_files:
        log.write(f"\nVideos ({len(video_files)} file{'s' if len(video_files) != 1 else ''} saved):\n")
        for number, filename in enumerate(video_files, 1):
            log.write(f"  {number}. {filename}\n")
    log.write("\n")


def import_posts(posts: list[dict[str, Any]], apify_run_id: str | None = None, output_root: Path | None = None) -> dict[str, int]:
    if not posts:
        return {"posts_new": 0, "photos_downloaded": 0, "photos_skipped": 0}
    source_group_url = posts[0].get("facebookUrl") or posts[0].get("inputUrl")
    if not source_group_url:
        raise ValueError("The first dataset item has no facebookUrl or inputUrl.")
    group_url = canonical_group_url(source_group_url)
    group_name = extract_group_name(group_url)
    if output_root is None:
        output_root = GROUPS_ROOT / group_name
    images_folder, videos_folder, metadata_folder = create_output_folders(output_root)
    state_path = metadata_folder / STATE_FILE_NAME
    state = load_state(state_path, group_url)
    jsonl_path = metadata_folder / METADATA_JSONL_NAME
    text_path = metadata_folder / METADATA_LOG_NAME
    result = {"posts_new": 0, "photos_downloaded": 0, "photos_skipped": 0, "videos_downloaded": 0, "videos_skipped": 0}
    newest: tuple[datetime, str] | None = None

    with jsonl_path.open("a", encoding="utf-8") as jsonl_log, text_path.open("a", encoding="utf-8") as text_log:
        for post in posts:
            post_id = extract_post_id(post)
            post_time = parse_post_time(post.get("time"))
            if post_time and (newest is None or (post_time, post_id) > newest):
                newest = (post_time, post_id)
            is_new_post = post_id not in state["posts"]
            if is_new_post:
                state["posts"][post_id] = {
                    "created_at": post.get("time"),
                    "imported_at": datetime.now(timezone.utc).isoformat(),
                    "metadata_written": False,
                }
                jsonl_log.write(json.dumps({"post_id": post_id, "post": post}, ensure_ascii=False) + "\n")
                result["posts_new"] += 1

            date_time, display_time = display_post_time(post_time)
            clean_user = sanitize_filename((post.get("user") or {}).get("name", "unknown"))
            base_name = f"{date_time.split('-')[0]}-{clean_user}-{date_time.split('-')[1]}"
            new_files: list[str] = []
            new_video_files: list[str] = []
            for attachment in photo_attachments(post):
                photo_url = image_url(attachment)
                assert photo_url
                key = attachment_key(attachment, photo_url)
                if key in state["attachments"]:
                    continue
                filename = choose_filename(images_folder, state, base_name, post_id)
                target = images_folder / filename
                existed_before_import = target.exists()
                error = None if existed_before_import else download_photo(photo_url, target)
                if error is None:
                    state["attachments"][key] = {"post_id": post_id, "filename": filename, "source_url": photo_url}
                    state["failed_downloads"].pop(key, None)
                    new_files.append(filename)
                    result["photos_downloaded"] += int(not existed_before_import)
                else:
                    state["failed_downloads"][key] = {
                        "post_id": post_id,
                        "source_url": photo_url,
                        "error": error,
                        "failed_at": datetime.now(timezone.utc).isoformat(),
                    }
                    result["photos_skipped"] += 1
                # Keep the asset mapping durable before moving to the next
                # download. This makes a restarted import skip completed
                # files rather than giving them a new collision suffix.
                save_state(state_path, state)
                time.sleep(0.5)
            for source_path, video, source_url in video_attachments(post):
                key = video_key(video, source_url)
                if key in state["videos"]:
                    continue
                filename = choose_video_filename(videos_folder, state, base_name, post_id)
                target = videos_folder / filename
                existed_before_import = target.exists()
                error = None if existed_before_import else download_video(source_url, target)
                if error is None:
                    state["videos"][key] = {"post_id": post_id, "filename": filename, "source_url": source_url, "source_path": source_path}
                    new_video_files.append(filename)
                    result["videos_downloaded"] += int(not existed_before_import)
                else:
                    result["videos_skipped"] += 1
                save_state(state_path, state)
                time.sleep(0.5)
            if (new_files or new_video_files) and not state["posts"][post_id].get("metadata_written", False):
                write_metadata_block(text_log, post, new_files, new_video_files, display_time)
                state["posts"][post_id]["metadata_written"] = True
            # Persist progress after every post so an interrupted large import
            # can resume without losing state or duplicating photos.
            jsonl_log.flush()
            text_log.flush()
            save_state(state_path, state)

    if newest:
        state["checkpoint"] = {"created_at": newest[0].isoformat(), "post_id": newest[1]}
    state["last_successful_sync_at"] = datetime.now(timezone.utc).isoformat()
    state["last_apify_run_id"] = apify_run_id
    save_state(state_path, state)
    return result


def apify_request(method: str, endpoint: str, token: str, **kwargs: Any) -> requests.Response:
    response = requests.request(method, f"{APIFY_API_ROOT}{endpoint}", headers={"Authorization": f"Bearer {token}"}, timeout=90, **kwargs)
    response.raise_for_status()
    return response


def run_apify_sync(group_url: str, token: str, actor: str, results_limit: int | None, input_overrides: dict[str, Any], lookback_hours: int, output_root: Path) -> tuple[list[dict[str, Any]], str]:
    actor_id = quote(actor, safe="~")
    payload: dict[str, Any] = {"startUrls": [{"url": group_url}], "viewOption": "CHRONOLOGICAL"}
    if results_limit:
        payload["resultsLimit"] = results_limit
    sync_start = checkpoint_start(group_url, lookback_hours, output_root)
    if sync_start:
        # This is the Actor's documented "Posts newer than" input.  It is an
        # optimisation only; the local post/attachment IDs remain the source
        # of truth for deduplication.
        payload["onlyPostsNewerThan"] = sync_start
    payload.update(input_overrides)
    started = apify_request("POST", f"/acts/{actor_id}/runs", token, json=payload).json()["data"]
    run_id = started["id"]
    print(f"Started Apify run: {run_id}")
    while True:
        run = apify_request("GET", f"/actor-runs/{run_id}?waitForFinish=60", token).json()["data"]
        status = run["status"]
        print(f"Apify status: {status}")
        if status == "SUCCEEDED":
            dataset_id = run["defaultDatasetId"]
            items = apify_request("GET", f"/datasets/{dataset_id}/items?format=json&clean=true", token).json()
            return items, run_id
        if status in {"FAILED", "ABORTED", "TIMED-OUT"}:
            raise RuntimeError(f"Apify run {run_id} ended with status {status}")


def main() -> None:
    # Preserve the README's original ``python download.py export.json`` form.
    if len(sys.argv) >= 2 and sys.argv[1] not in {"import", "sync", "-h", "--help"}:
        sys.argv.insert(1, "import")
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    import_parser = subparsers.add_parser("import", help="Import an exported Apify dataset JSON file")
    import_parser.add_argument("json_file", type=Path)
    import_parser.add_argument("--output", type=Path, help="Folder for images/ and metadata/ (default: the folder containing the JSON file)")
    sync_parser = subparsers.add_parser("sync", help="Run Apify and import its dataset directly")
    sync_parser.add_argument("group_url")
    sync_parser.add_argument("--token", default=os.getenv("APIFY_TOKEN"), help="Apify token (defaults to APIFY_TOKEN)")
    sync_parser.add_argument("--actor", default=DEFAULT_ACTOR)
    sync_parser.add_argument("--results-limit", type=int)
    sync_parser.add_argument("--lookback-hours", type=int, default=72, help="Re-scrape this much overlap before the saved checkpoint (default: 72)")
    sync_parser.add_argument("--input-file", type=Path, help="JSON object merged into the Actor input")
    sync_parser.add_argument("--output", type=Path, help=f"Folder for images/ and metadata/ (default: {GROUPS_ROOT}/<group-name>)")
    args = parser.parse_args()

    if args.command == "import":
        # Keep the dataset and its scraped output together: images/ and
        # metadata/ are created next to the JSON file unless --output is given.
        output_root = args.output or args.json_file.resolve().parent
        with args.json_file.open(encoding="utf-8") as source:
            posts = json.load(source)
        summary = import_posts(posts, output_root=output_root)
    else:
        if not args.token:
            parser.error("sync requires --token or the APIFY_TOKEN environment variable")
        output_root = args.output or GROUPS_ROOT / extract_group_name(canonical_group_url(args.group_url))
        overrides: dict[str, Any] = {}
        if args.input_file:
            with args.input_file.open(encoding="utf-8") as source:
                overrides = json.load(source)
            if not isinstance(overrides, dict):
                parser.error("--input-file must contain one JSON object")
        posts, run_id = run_apify_sync(args.group_url, args.token, args.actor, args.results_limit, overrides, args.lookback_hours, output_root)
        summary = import_posts(posts, run_id, output_root=output_root)
    print("Import complete: " + ", ".join(f"{name}={value}" for name, value in summary.items()))


if __name__ == "__main__":
    main()
