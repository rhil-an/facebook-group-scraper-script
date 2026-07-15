# Facebook Group Photo Downloader

Downloads photos from Facebook group posts using JSON data exported from the [Apify Facebook Groups Scraper](https://apify.com/apify/facebook-groups-scraper), then saves each image and a structured metadata log to your local device.

---

> **Disclaimer:** This tool is intended for use with **public** Facebook groups only. Users are responsible for ensuring their usage complies with Facebook's [Terms of Service](https://www.facebook.com/terms.php), applicable privacy laws, and the terms of any third-party services used (e.g. Apify). Downloaded data should be handled responsibly and not redistributed without the consent of the original authors.

---

## Overview

This tool is a two-stage pipeline:

1. **Scrape** — Use Apify's cloud-based Facebook Groups Scraper to extract post data (text, images, author info, timestamps) from any public Facebook group and export it as a JSON file.
2. **Download** — Run the included Python script (`download.py`) against that JSON file to download every photo and produce a structured metadata log on your local device.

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
3. Save the file to the same directory as `download.py`.

The exported file will have a name like:

```
dataset_facebook-groups-scraper_YYYY-MM-DD_HH-MM-SS-mmm.json
```

> **What data does the JSON contain?**  
> Each entry in the array represents one post and includes: post text, post URL, author name and ID, timestamp, like/reaction/share/comment counts, top comments, and an `attachments` array with photo URLs, thumbnails, and dimensions.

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

## Stage 2 — Downloading Photos Locally

### Prerequisites

- Python **3.10** or higher
- `requests` library

Install the dependency with:

```bash
pip install requests
```

---

### Step 6: Run the Script

Place the exported JSON file in the same folder as `download.py`, then run:

**Option 1 — Pass the JSON file as an argument (recommended):**

```bash
python download.py <path-to-json-file>
```

Example:

```bash
python download.py dataset_facebook-groups-scraper_YYYY-MM-DD_HH-MM-SS-mmm.json
```

**Option 2 — Use the default file name:**

If no argument is provided, the script looks for `testoutput.json` in the same directory:

```bash
python download.py
```

The script will print progress to the terminal as each photo is downloaded, and display a final summary when done.

---

### Step 7 (Optional): Merge two JSON exports

If you have scraped a group on multiple occasions and want to combine the exports without downloading duplicate photos, use the `merge` subcommand:

```bash
python download.py merge <old.json> <new.json>
```

This compares the two files, appends only posts that are not already in `<old.json>`, and writes the result back to `<old.json>`. Deduplication uses a stable post ID extracted from the attachment metadata (falling back to a SHA-256 fingerprint for text-only posts).

Example:

```bash
python download.py merge v1.json v2.json
```

After merging, run the script normally on the updated file to download any new photos:

```bash
python download.py v1.json
```

---

## Output

All output is saved inside a `facebook_groups/` folder created automatically in the same directory as the script. Each Facebook group gets its own sub-folder:

```
facebook_groups/
└── <group-name>/
    ├── images/               ← downloaded photos (.jpg)
    │   ├── YYMMDD-Username-HHMM.jpg
    │   ├── YYMMDD-Username-HHMM-1.jpg
    │   └── ...
    └── metadata/
        └── metadata.txt      ← structured log of every post & photo
```

### Image filename format

```
YYMMDD-<username>-HHMM.jpg
```

If a user posted multiple photos in the same post, a counter suffix is appended (e.g. `-1`, `-2`).

### Metadata file

`metadata/metadata.txt` groups all photos from the same post into a single block so the caption is only written once per post:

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
     Saved to : C:\...\facebook_groups\your.group\images\260623-John_Doe-1004.jpg
  2. 260623-John_Doe-1004-1.jpg
     Saved to : C:\...\facebook_groups\your.group\images\260623-John_Doe-1004-1.jpg
  3. 260623-John_Doe-1004-2.jpg
     Saved to : C:\...\facebook_groups\your.group\images\260623-John_Doe-1004-2.jpg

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

---

## Notes

- Only **public** Facebook groups can be scraped. Private groups require login credentials, which goes against Facebook's Terms of Service.
- The **Date & Time** in `metadata.txt` and image filenames reflects the **original post publication date**, converted to your local timezone. If the timestamp is missing or unparseable, the current time is used as a fallback.
- The script adds a **0.5-second delay** between downloads to avoid overloading CDN servers.
- Photos that fail to download (non-200 HTTP response or network error) are counted as **skipped** and reported in the terminal summary.
- Characters invalid in filenames (`/ \ : * ? " < > |`) are automatically stripped from usernames.
- If you need to scrape data for multiple groups, run Apify separately for each group and export a separate JSON file per group. Run the script once per JSON file — each run creates its own sub-folder named after that group.

---

## Pricing Reference (Apify)

| Plan | Monthly Cost | Approximate Posts/Month |
|---|---|---|
| Free | $0 | ~1,000 posts |
| Starter | $29 | ~5,800 posts |
| Scale | $199 | Higher volume |
| Business | $999 | Largest volume |

Prices are approximate and subject to change. See [apify.com/pricing](https://apify.com/pricing) for current rates.
