# Facebook Group Photo & Video Downloader

Downloads photos and videos from Facebook group posts using JSON data exported from the [Apify Facebook Groups Scraper](https://apify.com/apify/facebook-groups-scraper), then saves each image, playable MP4, and a structured metadata log to your local device.

---

> **Disclaimer:** This tool is intended for use with **public** Facebook groups only. Users are responsible for ensuring their usage complies with Facebook's [Terms of Service](https://www.facebook.com/terms.php), applicable privacy laws, and the terms of any third-party services used (e.g. Apify). Downloaded data should be handled responsibly and not redistributed without the consent of the original authors.

---

## Overview

This tool is a two-stage pipeline:

1. **Scrape** — Use Apify's cloud-based Facebook Groups Scraper to extract post data (text, images, videos, author info, timestamps) from any public Facebook group and export it as a JSON file.
2. **Download** — Run the included Python script (`download.py`) against that JSON file to download every photo and playable video, then produce a structured metadata log on your local device.

---

## Stage 1 — Scraping with Apify

### Step 1: Create an Apify Account

1. Go to [https://console.apify.com/sign-up](https://console.apify.com/sign-up).
2. Register using your **email address**, or sign up with **Google** or **GitHub**.
3. Verify your email address if prompted.
4. You will land on the Apify Console dashboard. No credit card is required for the free plan.

> **Free plan note:** Apify's free plan allows you to scrape up to **1,000 posts** before needing to upgrade. The Facebook Groups Scraper costs approximately **$2.60 per 1,000 posts** on paid plans.

---

### Step 2: Open the Facebook Groups Scraper

1. Navigate to the Actor page:  
   [https://apify.com/apify/facebook-groups-scraper](https://apify.com/apify/facebook-groups-scraper)
2. Click the **"Try for free"** or **"Use"** button. This opens the Actor in the Apify Console.
3. You will be taken to the **Input** configuration tab.

---

### Step 3: Configure the Scraper Input

Fill in the input fields on the Actor's Input tab. The only **required** field is the group URL.

| Field | Description | Example |
|---|---|---|
| **Facebook group URLs** | URL(s) of the public Facebook group(s) to scrape. Only public groups are supported. | `https://www.facebook.com/groups/your-group-name` |
| **Number of posts** | How many posts to retrieve. Leave blank to scrape as many as possible. | `200` |
| **Sorting order** | Order in which posts are fetched: `CHRONOLOGICAL` (newest first), `RECENT_ACTIVITY`, `TOP_POSTS`, or `CHRONOLOGICAL_LISTINGS` (buy/sell groups). | `CHRONOLOGICAL` |
| **Search by letter** | Optional single-letter or keyword filter. Without login, keyword search is very limited — use a single letter for better results. | `a` |
| **Search keyword by year** | Filter posts to a specific year. Requires the search letter field to also be filled. | `2024` |
| **Posts newer than** | Only fetch posts from this date onward. Accepts `YYYY-MM-DD`, ISO timestamps, or relative values like `2 months`. | `2026-01-01` |

> **Tip:** You can add multiple group URLs at once by clicking **"Add item"** under the URL field.

A minimal JSON input example (visible on the **Input** tab) looks like this:

```json
{
  "startUrls": [
    { "url": "https://www.facebook.com/groups/your-group-name" }
  ],
  "resultsLimit": 200,
  "viewOption": "CHRONOLOGICAL"
}
```

---

### Step 4: Run the Scraper

1. Click **"Save & Start"** (or just **"Start"**) to launch the Actor run.
2. Wait for the run to complete. Progress is shown in real time in the **Console** tab. A typical run of 200 posts takes under 2 minutes.
3. When the status changes to **SUCCEEDED**, your data is ready.

---

### Step 5: Export the JSON File

1. Click the **"Output"** tab (or **"Storage" → "Datasets"** in the left sidebar).
2. Click **"Export"** and select **JSON** as the format.
3. Save the file into a folder of your choice — one folder per group is
   recommended. The downloaded images, videos, and metadata will be placed in
   that same folder, next to the JSON file.

The exported file will have a name like:

```
dataset_facebook-groups-scraper_YYYY-MM-DD_HH-MM-SS-mmm.json
```

> **What data does the JSON contain?**  
> Each entry in the array represents one post and includes: post text, post URL, author name and ID, timestamp, like/reaction/share/comment counts, top comments, and an `attachments` array with photo URLs, video stream metadata, thumbnails, and dimensions.

### Exported JSON Schema

Each item in the exported JSON array is a post object with the following fields:

**Root Object**

| Field | Type | Description |
|---|---|---|
| `facebookUrl` | String | The URL link to the Facebook group. |
| `text` | String | The text caption or message content of the post. |
| `attachments` | Array | Optional array containing media (photos, videos, or unavailable content notices). |
| `user` | Object | Nested object detailing the author of the post. |
| `likesCount` | Number | The total count of likes the post received. |
| `commentsCount` | Number | The total count of comments on the post. |

**`user` Object**

| Field | Type | Description |
|---|---|---|
| `user.id` | String | The unique identifier string for the user account. |
| `user.name` | String | The display name of the user. |
| `user.profilePic` | String | The URL pointing to the user's profile picture. |

**`attachments` Array Items**

| Field | Type | Description |
|---|---|---|
| `attachments.thumbnail` | String | The URL for the media's thumbnail image. |
| `attachments.__typename` | String | Specifies the type of media, such as `"Photo"` or `"Video"`. |
| `attachments.__isMedia` | String | Alternative media type identifier. |
| `attachments.id` | String | The unique identifier for the specific attachment. |
| `attachments.url` | String | The web address linking directly to the media asset or photo set. |
| `attachments.image` | Object | Contains image metadata including the `uri` (String), `height` (Number), and `width` (Number). |
| `attachments.photo_image` | Object | Alternative object for image metadata. |
| `attachments.feedback` | Object | Contains engagement rules, such as `can_viewer_comment` (Boolean) and a feedback `id` (String). |
| `attachments.ocrText` | String | Extracted optical character recognition text (defaults to `"No photo description available."`). |
| `attachments.is_playable` | Boolean | Indicates whether the attachment is a playable media file. |
| `attachments.mediaset_token` | String | An identifier token used for grouped media sets or photo albums. |
| `attachments.video_grid_render` | Object | Detailed metadata for video attachments (IDs, durations, playback settings, stream URLs). |
| `attachments.description` | Object | Fallback text for unavailable or deleted content. |
| `attachments.title_with_entity` | Object | Alternative fallback text styling and strings for deleted/unavailable content. |

---

## Stage 2 — Downloading Photos and Videos Locally

### Prerequisites

- Python **3.10** or higher
- `requests` library

Install the dependency with:

```bash
pip install requests
```

---

### Step 6: Import an exported JSON file

Put the exported JSON file in its own folder (one folder per group), then pass
it to the importer:

```bash
python download.py <path-to-json-file>
```

Example:

```bash
python download.py my-group/dataset_facebook-groups-scraper_YYYY-MM-DD_HH-MM-SS-mmm.json
```

The downloaded `images/`, `videos/`, and `metadata/` folders are created
**next to the JSON file**, so the original dataset and everything scraped from
it stay together in one place:

```
my-group/
├── dataset_facebook-groups-scraper_....json
├── images/
├── videos/
└── metadata/
```

To send the output somewhere else instead, pass `--output <folder>`:

```bash
python download.py import my-group/dataset.json --output some/other/folder
```

The explicit equivalent of the short form is:

```bash
python download.py import my-group/dataset_facebook-groups-scraper_YYYY-MM-DD_HH-MM-SS-mmm.json
```

The importer stores a per-group `metadata/sync_state.json`. Re-importing an
export is safe: posts are identified by Facebook's stable `legacyId`, photos by
their attachment ID, and videos by their Facebook video ID, so already imported
records are not downloaded again.
Keep each group's exports in its own folder — the state file belongs to one
group, and importing a different group's dataset into the same folder is
rejected.

### Step 7: Run an automated Apify sync

#### Find your Apify API token

1. Sign in to the [Apify Console](https://console.apify.com/).
2. In the left sidebar, open **Settings**.
3. Select **API & Integrations**.
4. Under **API tokens**, create a token if needed, or copy an existing token.

Store the token in the `APIFY_TOKEN` environment variable or, for GitHub
Actions, in a repository secret also named `APIFY_TOKEN`. Do not put a token in
`sync_groups.json`, source code, documentation, or a Git commit. A personal
token uses the owner account's Apify quota and billing; use a project-owned or
scoped token when handing the project to another maintainer.

Set your Apify API token in `APIFY_TOKEN`, then run:

```bash
python download.py sync https://www.facebook.com/groups/your-group-name
```

This starts `apify/facebook-groups-scraper`, waits for it to finish, fetches the
JSON dataset directly, and imports it. See [Incremental sync](#incremental-sync-posts-newer-than)
below for how later runs limit what Apify scrapes.

Sync output defaults to `facebook_groups/<group-name>/` (this is what the
GitHub Actions workflow commits between runs). Pass `--output <folder>` to
store images, videos, and metadata in a folder of your choice instead.

#### Keeping a group in scheduled sync

To have GitHub Actions check a group again automatically, add that group's URL
to `sync_groups.json`. The workflow reads every URL in this file and runs one
`python download.py sync <group-url>` command for each one.

The repository starts with a placeholder:

```json
[
  "https://www.facebook.com/groups/replace-this-group-name"
]
```

Replace the placeholder with the public group URL before enabling or running
the workflow. Add more groups as additional items in the JSON array:

```json
[
  "https://www.facebook.com/groups/first-group",
  "https://www.facebook.com/groups/second-group"
]
```

This list is required for **scheduled GitHub Actions syncs** only. A manual
command such as `python download.py sync <group-url>` works without adding the
group to `sync_groups.json`; as long as it uses the same output folder, it will
still use that group's saved `metadata/sync_state.json` for an incremental sync.

### Incremental sync (Posts newer than)

`download.py sync` does **not** ask Apify to re-scrape an entire group's history
on every run. Instead, it uses the saved checkpoint in
`metadata/sync_state.json` to send Apify a **Posts newer than** date filter
(`onlyPostsNewerThan` in the Actor input).

| Run | What the script sends to Apify |
|---|---|
| **First sync** for a group | No date filter — Apify scrapes all posts it can reach. |
| **Later syncs** | `onlyPostsNewerThan` set to the checkpoint's newest post time **minus** the lookback window (default **72 hours**). |

Example: if the last successful sync recorded a newest post at `2026-08-10T12:00:00Z`,
the next sync sends Apify:

```json
{
  "onlyPostsNewerThan": "2026-08-07T12:00:00Z"
}
```

That 72-hour overlap is deliberate. It re-scrapes a short window before the
checkpoint so delayed or out-of-order posts are not missed. On a **weekly**
schedule, Apify therefore only needs to cover roughly the last **10 days**
(7 days since the last run plus the 72-hour overlap), not the full group
history.

Two layers keep work and cost down:

1. **Apify date filter** — limits how far back the Actor scrapes (fewer billed
   posts, faster runs).
2. **Local deduplication** — even if Apify returns posts you already have,
   `sync_state.json` skips re-downloading known posts, photos, and videos by
   their stable Facebook IDs.

Use `--lookback-hours 168` to widen the overlap (for example, 7 days instead
of 3). Use `--input-file actor-input.json` to merge other documented Apify Actor
fields into the run (`resultsLimit`, a manual `onlyPostsNewerThan`, and so on).
Values in the input file override the defaults computed by the script.

---

## Stage 3 — Scheduled syncs with GitHub Actions

The repository ships with `.github/workflows/sync.yml`, which runs
`python download.py sync` on a schedule and commits any new photos, videos,
and the updated `sync_state.json` back to the repository. Committing the state
file is
what lets each scheduled run continue from the previous checkpoint, since
GitHub-hosted runners start from a clean checkout every time.

### Setup

1. Push this repository to GitHub. A **private** repository is strongly
   recommended, because scraped photos, videos, and post metadata contain real
   users' content.
2. `facebook_groups/` is gitignored so ordinary pushes stay code-only; the
   workflow force-adds it in CI. Optionally seed the checkpoint before the
   first scheduled run so it does not re-scrape the whole group:

   ```bash
   git add -f facebook_groups/<group-name>/metadata/sync_state.json
   git commit -m "Seed sync checkpoint"
   ```
3. In the repository, open **Settings → Secrets and variables → Actions** and
   add a secret named `APIFY_TOKEN` containing your Apify API token
   (Apify Console → **Settings → API & Integrations**). Never commit the token
   itself.
4. Replace the placeholder in `sync_groups.json` with each public Facebook
   group URL that GitHub Actions should check. For every later automated
   re-scrape, make sure that group remains in this file.
5. Trigger a first run manually from the **Actions** tab (**Facebook group
   sync → Run workflow**) to confirm the token and permissions work.

### Configure the automated schedule

The workflow is configured in `.github/workflows/sync.yml`. Scheduled runs are
currently disabled, so the workflow can only be started manually from GitHub's
**Actions** tab.

To make GitHub check the listed groups automatically:

1. Confirm that every group you want to re-scrape is listed in
   `sync_groups.json`. The workflow runs one sync for each URL in this file.
2. Open `.github/workflows/sync.yml`.
3. Remove the `#` characters from the `schedule:` and `cron:` lines near the
   top of the file.
4. Set the `cron` value to the day and time you want, then commit and push the
   change to GitHub.
5. Run **Actions → Facebook group sync → Run workflow** once to test the token,
   group list, and repository write permissions before relying on the schedule.

The enabled weekly schedule should look like this:

```yaml
on:
  schedule:
    - cron: "17 2 * * 1"
  workflow_dispatch: {}
```

GitHub Actions cron schedules always use **UTC**, not your computer's local
time. `"17 2 * * 1"` means every Monday at 02:17 UTC (10:17 AM in Malaysia,
MYT/UTC+8).

Common examples:

| When to run | Cron value | Malaysia time (MYT) |
|---|---|---|
| Every Monday | `"17 2 * * 1"` | Monday, 10:17 AM |
| Every Friday | `"0 18 * * 5"` | Saturday, 2:00 AM |
| Monthly, on the 3rd | `"17 2 3 * *"` | 3rd of each month, 10:17 AM |

To stop automatic runs without removing the workflow, add `#` back before the
`schedule:` and `cron:` lines. Manual runs remain available through
`workflow_dispatch`.

### Weekly or monthly?

The Actor is **pay per result**: you are charged per post returned
(≈ $5 per 1,000 posts on the free plan), not per run, so running more often
costs almost nothing extra. The default schedule is **weekly**, which is the
better fit for the free plan's $5/month credit:

- The credit resets monthly and does **not** roll over, so spreading runs
  across the month uses the same budget either way.
- Without a login, the Actor cannot reliably page far back through a group's
  history. A monthly run on an active group risks a gap the scraper can no
  longer reach; a weekly run only ever needs to cover the last ~10 days
  (7 days plus the 72-hour checkpoint overlap).
- Posts deleted mid-month are still captured, and a failed run loses at most
  one week, which the next run's overlap recovers.

The only overhead of weekly runs is the checkpoint overlap being re-scraped
four times a month instead of once — roughly 25% more billed posts. Weekly
fits the free credit as long as the group averages fewer than ~25 posts per
day. Only if the group is busier than that (or you want maximum headroom)
should you switch to monthly by changing the cron line, e.g.
`"17 2 3 * *"` for the 3rd of every month.

---

## Output

For **imports**, all output is saved next to the dataset JSON file, so each
group's folder holds both the original export and everything scraped from it:

```
my-group/
├── dataset_facebook-groups-scraper_....json   ← your Apify export
├── images/               ← downloaded photos (.jpg)
│   ├── YYMMDD-Username-HHMM.jpg
│   ├── YYMMDD-Username-HHMM-1.jpg
│   └── ...
├── videos/               ← downloaded videos (.mp4)
│   ├── YYMMDD-Username-HHMM.mp4
│   └── ...
└── metadata/
    ├── metadata.txt      ← append-only human-readable post log
    ├── metadata.jsonl    ← one complete JSON post record per line
    └── sync_state.json   ← IDs, filenames, and incremental-sync checkpoint
```

For **syncs** (no JSON file involved), output defaults to
`facebook_groups/<group-name>/` with the same `images/`, `videos/`, and
`metadata/` layout. Both commands accept `--output <folder>` to choose any
location.

### Filename format

Photos and videos share the same readable base name:

```
YYMMDD-<username>-HHMM.jpg   ← photos
YYMMDD-<username>-HHMM.mp4   ← videos
```

If the readable base name collides, the post ID and a counter are appended (for
example, `260623-John_Doe-1004-3474941406018807-1.jpg`). This keeps the original
format for normal media while making filenames stable across later syncs.

### Metadata file

`metadata/metadata.txt` appends one block for each newly imported post with
photos or videos, so existing metadata is not overwritten. `metadata/metadata.jsonl`
contains the complete original post objects for direct use by an album or
annotation application.

```
============================================================
POST #1
============================================================
Posted by   : John Doe
Date & Time : 23 Jun 2026, 10:04 AM
Post Link   : https://www.facebook.com/groups/your.group/permalink/<post-id>/

Caption     : This is the post caption.
              Additional lines are indented.

Photos (3 images saved):
  1. 260623-John_Doe-1004.jpg
  2. 260623-John_Doe-1004-1.jpg
  3. 260623-John_Doe-1004-2.jpg

Videos (1 file saved):
  1. 260623-John_Doe-1004.mp4

============================================================
POST #2
...
```

| Field | Description |
|---|---|
| `Posted by` | Display name of the person who made the post |
| `Date & Time` | The original publish date and time of the post (converted to local time) |
| `Post Link` | Direct permalink to the individual Facebook post |
| `Caption` | The post's text content (written once, even for multi-photo posts) |
| `Photos` | Numbered list of saved image filenames and their full path on disk |
| `Videos` | Numbered list of saved MP4 filenames; video thumbnails are not imported as photos |

### Video downloads

When an Apify post exposes a direct progressive video stream, the importer saves the
actual `.mp4` under `videos/`, using the same readable date-author-time format as photos.
Video attachments are detected from nested GraphQL fields such as
`videoDeliveryLegacyFields`; the importer prefers HD over SD when both are present.
Video thumbnails are **not** saved as photos.

The stable Facebook video ID is stored in `metadata/sync_state.json["videos"]`, together
with the parent post ID, source URL, source path, and local filename. Re-running the
same import skips every known photo and video, so it does not create duplicate files.

Facebook's video CDN links are temporary. Import a fresh Apify dataset immediately after
the scrape finishes; if a stream URL has expired or is absent, the importer records it as
`videos_skipped` in the terminal summary instead of substituting a static thumbnail.

---

## Notes

- Only **public** Facebook groups can be scraped. Private groups require login credentials, which goes against Facebook's Terms of Service.
- The **Date & Time** in `metadata.txt` and image filenames reflects the group post's top-level `time` field (its creation time), converted to your local timezone. This deliberately does not use a reshared post's `sharedPost.time`.
- The script adds a **0.5-second delay** between downloads to avoid overloading CDN servers.
- Photos and videos that fail to download (non-200 HTTP response or network error) are counted as **skipped** and reported in the terminal summary (`photos_skipped`, `videos_skipped`).
- Characters invalid in filenames (`/ \ : * ? " < > |`) are automatically stripped from usernames.
- If you need to scrape data for multiple groups, run Apify separately for each group and export a separate JSON file per group. Put each export in its own folder and run the script once per JSON file — each folder holds one group's dataset, images, videos, and metadata. Mixing two groups' datasets in one folder is rejected by the state file check.

---

## Pricing Reference (Apify)

| Plan | Monthly Cost | Approximate Posts/Month |
|---|---|---|
| Free | $0 | ~1,000 posts |
| Starter | $29 | ~5,800 posts |
| Scale | $199 | Higher volume |
| Business | $999 | Largest volume |

Prices are approximate and subject to change. See [apify.com/pricing](https://apify.com/pricing) for current rates.
