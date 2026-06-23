import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def extract_original_filename(url: str) -> str:
    """Return the bare filename from a CDN URL, stripping query parameters."""
    path = urlparse(url).path   # e.g. /v/t1.0-9/1234567890_n.jpg
    return Path(path).name or url


def sanitize_filename(name: str) -> str:
    """Remove or replace characters that are invalid in file/folder names."""
    # Strip surrounding whitespace first
    name = name.strip()
    # Replace spaces with underscores
    name = name.replace(" ", "_")
    # Remove characters that are invalid on Windows and Unix filesystems
    name = re.sub(r'[/\\:*?"<>|]', "", name)
    # Strip leading/trailing underscores and dots that may be left over
    name = name.strip("._")
    # If nothing remains after sanitizing (e.g. all-punctuation names),
    # fall back to a placeholder so we never produce an empty filename.
    return name if name else "unknown_user"


def extract_group_name(facebook_url: str) -> str:
    """
    Extract the trailing group slug from a Facebook group URL.

    Example:
        "https://www.facebook.com/groups/gt.trading" → "gt.trading"
    """
    parts = facebook_url.rstrip("/").split("/")
    slug = parts[-1] if parts else ""
    return slug if slug else "unknown_group"


def get_photo_url(attachment: dict) -> str | None:
    """
    Return the best available photo URL from an attachment object.

    Priority order:
      1. attachment['image']['uri']       (scraped photo objects)
      2. attachment['photo_image']['uri'] (alternate photo objects)
      3. attachment['thumbnail']          (fallback CDN thumbnail)
    """
    if "image" in attachment and isinstance(attachment["image"], dict):
        uri = attachment["image"].get("uri")
        if uri:
            return uri
    if "photo_image" in attachment and isinstance(attachment["photo_image"], dict):
        uri = attachment["photo_image"].get("uri")
        if uri:
            return uri
    if "thumbnail" in attachment and attachment["thumbnail"]:
        return attachment["thumbnail"]
    return None


def download_photo(url: str, save_path: Path) -> bool:
    """
    Download a photo from *url* and write it to *save_path*.

    Returns True on success, False on any error.
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }
    try:
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 200:
            save_path.write_bytes(response.content)
            return True
        print(f"  [WARN] HTTP {response.status_code} for URL: {url}")
        return False
    except requests.RequestException as exc:
        print(f"  [ERROR] Failed to download {url}: {exc}")
        return False


# ---------------------------------------------------------------------------
# Folder setup
# ---------------------------------------------------------------------------

GROUPS_ROOT = Path("facebook_groups")


def create_output_folders(group_name: str) -> tuple[Path, Path, Path]:
    """
    Create and return (main_folder, images_folder, metadata_folder) as Path objects.

    All group folders are nested inside a shared parent directory so every
    run stays organised in one place:

    facebook_groups/
    └── <group_name>/
        ├── images/
        └── metadata/
    """
    GROUPS_ROOT.mkdir(exist_ok=True)
    main_folder   = GROUPS_ROOT / group_name
    images_folder = main_folder / "images"
    meta_folder   = main_folder / "metadata"
    main_folder.mkdir(exist_ok=True)
    images_folder.mkdir(exist_ok=True)
    meta_folder.mkdir(exist_ok=True)
    return main_folder, images_folder, meta_folder


# ---------------------------------------------------------------------------
# Main program
# ---------------------------------------------------------------------------

def run(json_file_path: str) -> None:
    # Load JSON
    json_path = Path(json_file_path)
    if not json_path.exists():
        print(f"[ERROR] File not found: {json_file_path}")
        sys.exit(1)

    with json_path.open(encoding="utf-8") as f:
        posts = json.load(f)

    if not posts:
        print("[ERROR] JSON file is empty or contains no posts.")
        sys.exit(1)

    # Derive folder name from the first post's facebookUrl
    group_name = extract_group_name(posts[0].get("facebookUrl", ""))
    main_folder, images_folder, meta_folder = create_output_folders(group_name)
    meta_file_path = meta_folder / "metadata.txt"

    print(f"Group      : {group_name}")
    print(f"Images dir : {images_folder.resolve()}")
    print(f"Metadata   : {meta_file_path.resolve()}")
    print(f"Posts found: {len(posts)}")
    print("-" * 60)

    # Track filenames already used to handle duplicates
    seen_filenames: set[str] = set()

    downloaded = 0
    skipped = 0
    post_number = 0  # counts only posts that have at least one downloaded photo

    with meta_file_path.open("w", encoding="utf-8") as meta_file:

        for post_index, post in enumerate(posts, start=1):
            facebook_url = post.get("facebookUrl", "")
            post_url = post.get("url", facebook_url)  # direct permalink; fall back to group URL
            text = post.get("text") or ""
            user_name = (post.get("user") or {}).get("name", "unknown")
            clean_name = sanitize_filename(user_name)

            # Capture download time once per post so all photos from the
            # same post share an identical date/time prefix.
            now = datetime.now()
            date_str = now.strftime("%y%m%d")   # format: YYMMDD, e.g. "260622"
            time_str = now.strftime("%H%M")     # format: HHMM, e.g. "1430"
            display_datetime = now.strftime("%d %b %Y, %I:%M %p")
            base_name = f"{date_str}-{clean_name}-{time_str}"

            attachments = post.get("attachments", [])
            if not attachments:
                continue  # post has no photos; nothing to download

            # ------------------------------------------------------------------
            # Download all photos for this post first, collecting results so we
            # can write a single grouped block in the metadata file afterwards.
            # ------------------------------------------------------------------
            photo_results: list[dict] = []

            for attachment in attachments:
                # Skip media-set-link entries (they have a mediaset_token but
                # no actual image content)
                if "mediaset_token" in attachment:
                    continue

                photo_url = get_photo_url(attachment)
                if photo_url is None:
                    continue

                # Build a unique filename (duplicate handling)
                candidate = base_name + ".jpg"
                if candidate in seen_filenames:
                    counter = 1
                    while True:
                        candidate = f"{base_name}-{counter}.jpg"
                        if candidate not in seen_filenames:
                            break
                        counter += 1
                final_name = candidate
                seen_filenames.add(final_name)

                save_path = images_folder / final_name

                print(f"  [{post_index}] Downloading → {final_name}")
                success = download_photo(photo_url, save_path)

                if success:
                    downloaded += 1
                    photo_results.append({
                        "filename": final_name,
                        "location": str(save_path.resolve()),
                        "original": extract_original_filename(photo_url),
                    })
                else:
                    skipped += 1

                # Polite delay to avoid hammering CDN servers
                time.sleep(0.5)

            # ------------------------------------------------------------------
            # Write one grouped block per post (only if at least one photo
            # downloaded successfully).
            # ------------------------------------------------------------------
            if not photo_results:
                continue

            post_number += 1
            meta_file.write("=" * 60 + "\n")
            meta_file.write(f"POST #{post_number}\n")
            meta_file.write("=" * 60 + "\n")
            meta_file.write(f"Posted by   : {user_name}\n")
            meta_file.write(f"Date & Time : {display_datetime}\n")
            meta_file.write(f"Post Link   : {post_url}\n")
            meta_file.write("\n")

            # Caption — indent each line so it stands out visually
            caption_label = "Caption     :"
            if text:
                caption_lines = text.splitlines()
                meta_file.write(f"{caption_label} {caption_lines[0]}\n")
                for line in caption_lines[1:]:
                    meta_file.write(f"              {line}\n")
            else:
                meta_file.write(f"{caption_label} (no caption)\n")

            meta_file.write("\n")

            # Photo list
            photo_count = len(photo_results)
            meta_file.write(
                f"Photos ({photo_count} image{'s' if photo_count != 1 else ''} saved):\n"
            )
            for i, photo in enumerate(photo_results, start=1):
                meta_file.write(f"  {i}. {photo['filename']}\n")
                meta_file.write(f"     Saved to : {photo['location']}\n")

            meta_file.write("\n")

    print("-" * 60)
    print(f"Done. Downloaded: {downloaded}  |  Failed/skipped: {skipped}")
    print(f"Photos   → {images_folder.resolve()}")
    print(f"Metadata → {meta_file_path.resolve()}")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        # Default to testoutput.json in the same directory as this script
        default_json = Path(__file__).parent / "testoutput.json"
        print(f"No JSON path provided. Using default: {default_json}")
        run(str(default_json))
    else:
        run(sys.argv[1])
