# Facebook media workflow

This utility runs an existing, authorised Apify Facebook Groups Scraper task and saves
the media URLs returned in its dataset as local files. It supports normal Facebook photo
attachments and real video files; it does **not** automate a Facebook login, revisit
posts, or recover expired URLs.

## Output

Choose an empty output folder. The script creates `images/`, `videos/`, and
`media_manifest.json`. Video files are named:

```text
videos/<facebook-post-id>_<facebook-video-id>.mp4
```

The manifest records the asset type, Facebook post ID/permalink, video or photo ID,
source location in the raw Apify object, filename, and download status.

## Download immediately

Facebook video URLs returned by Apify are temporary CDN URLs that can expire in hours or
days. Run the downloader immediately after the task succeeds. It prefers a direct HD MP4
URL, falls back to SD, and records unavailable assets as failures. It does not revisit a
Facebook post for a replacement URL.

## Apify setup

1. In [Apify Console](https://console.apify.com/), open **Facebook Groups Scraper**.
2. Configure the authorised group URL and output options, then choose **Save as task**.
3. Find the task ID at the end of its URL:

   ```text
   https://console.apify.com/actors/tasks/HG7ML7M8z78YcAPEB/input
   ```

4. In **Settings → Integrations**, create an API token that can run the task and read its
   dataset. Keep this token private and never commit it.

## Run a fresh scrape and download media

```powershell
$env:APIFY_API_TOKEN = "paste-your-token-here"
python media-workflow/facebook_media_workflow.py `
  --apify-task YOUR_TASK_ID `
  --output .\exports\facebook-2026-08-13 `
  --include-photos
```

`--include-photos` downloads standard Facebook `Photo` attachments. It intentionally
excludes generic/link-preview and shared-content imagery.

## Existing dataset and verification

```powershell
python media-workflow/facebook_media_workflow.py `
  --dataset C:\path\to\dataset.json `
  --output .\exports\facebook-2026-08-13
```

Use `--dry-run` to generate a manifest without network requests. Use `--reconcile` to
verify already-downloaded MP4s are present, non-empty, and valid MP4 containers without
downloading again.

Use this only with access you are authorised to use and in accordance with the relevant
platform terms and privacy obligations.
