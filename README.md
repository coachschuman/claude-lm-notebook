# claude-lm-notebook

Twice-daily Instagram carousels built from NotebookLM PDF presentations.

## How it works

A GitHub Actions cron fires at **13:00 UTC** and **22:00 UTC**. On each run:

1. Lists PDFs in a configured Google Drive folder (via service account).
2. Picks the oldest one not in `state/posted.json`.
3. Renders a cover slide + one slide per PDF page (max 10 total, 1080x1350).
4. Extracts the full text and asks the Claude API for a caption + hashtags.
5. Commits the rendered JPEGs to `posted/<timestamp>-<slug>/` on this branch.
6. POSTs `{ caption, image_urls, title, ... }` to a Make.com webhook — the Make
   scenario handles the actual Instagram post.
7. Appends the post to `state/posted.json` and commits.

`raw.githubusercontent.com` serves the images, so **the repo must be public**
(or the Make scenario must handle authenticated image fetches).

## One-time setup

### 1. Google Drive service account

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/) and enable the Drive API.
2. Create a service account, download its JSON key.
3. In Drive, share the folder containing your NotebookLM PDFs with the service
   account's `client_email` (Viewer is enough).
4. Copy the Drive folder ID from the URL (`https://drive.google.com/drive/folders/<ID>`).

### 2. Make.com scenario

Create a scenario with these modules:

1. **Webhooks → Custom webhook** (receives the JSON payload).
2. **Instagram for Business → Create a Photo/Carousel Post** (map `caption` and
   the `image_urls` array to carousel items).

Copy the webhook URL.

### 3. Anthropic API key

Get a key at [console.anthropic.com](https://console.anthropic.com/).

### 4. Repository secrets

In GitHub → Settings → Secrets and variables → Actions, add:

| Secret | Value |
| --- | --- |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Full contents of the service account JSON key |
| `DRIVE_FOLDER_ID` | The Drive folder ID |
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `MAKE_WEBHOOK_URL` | The Make.com webhook URL |

### 5. Branding

Edit `config.json`:

```json
{
  "handle": "@your_handle",
  "brand_name": "NotebookLM Digest",
  ...
}
```

The cover slide uses `brand_name`, `handle`, and the colors under `cover.*`.

## Testing

Manual run from the Actions tab → **Post Instagram carousel** → Run workflow.
Set the `dry_run` input to `true` to render + commit slides without calling the
webhook or updating `posted.json` — useful for previewing a new PDF.

## Layout

```
.github/workflows/post.yml  # twice-daily cron
scripts/
  post_carousel.py          # orchestrator
  drive.py                  # Drive list + download
  render.py                 # cover slide + PDF page renders
  caption.py                # Claude API caption
  state.py                  # posted.json read/write
config.json                 # branding + render settings
state/posted.json           # which Drive IDs have shipped
posted/<date>-<slug>/       # rendered JPEGs (the public carousel sources)
```

## Notes & limits

- Instagram carousels cap at **10 images**; the cover eats one slot, so up to
  **9 PDF pages** are rendered per post. Put the most important pages first in
  the source PDF.
- PDF slides are rendered at 200 DPI and letterboxed onto a 1080x1350 4:5
  canvas with white padding to match Instagram's portrait carousel ratio.
- GitHub Actions cron is best-effort — runs can be delayed a few minutes when
  GH is busy.
- The state file and rendered slides are committed back to
  `claude/instagram-carousel-pdf-poster-utYKB`. If you rename the branch,
  update the `ref:` and `cron` workflow accordingly.
