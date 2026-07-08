# AI NOW

AI NOW is a free static PWA for catching up on AI product updates, tips, model releases, comparisons, and high-signal YouTube creator videos.

It follows the `niziu-now` pattern:

- `docs/` static PWA for GitHub Pages
- `collector/collect.py` for generating `docs/data/feed.json`
- GitHub Actions for scheduled collection and Pages deployment

## What It Collects

- Official RSS feeds for Anthropic, OpenAI, Google/DeepMind, Meta, Mistral, and other tracked AI entries.
- Google News RSS and major AI media RSS as supplemental sources.
- YouTube Data API v3 creator discovery when `YT_API_KEY` is set.
- Known X and TikTok profile links are shown as links because free official follower/stat search APIs are not available for this use case.

## Free API Needed

### YouTube Data API v3

Purpose: automatically discover strong AI creators and collect video stats.

Free quota: Google commonly provides a default daily quota for YouTube Data API projects. `search.list` is expensive, so this collector limits searches per AI through `YT_MAX_SEARCHES_PER_AI`.

Environment variable:

```bash
YT_API_KEY=your_key_here
```

Tunable thresholds:

```bash
MIN_SUBSCRIBERS=30000
MIN_VIEWS=20000
MIN_UPLOADS=20
PUBLISHED_WITHIN_DAYS=30
YT_MAX_SEARCHES_PER_AI=2
```

Without `YT_API_KEY`, the collector still works with RSS sources only.

## Local Run

### Mac

1. Install Python 3 from [python.org](https://www.python.org/downloads/) if `python3 --version` does not work.
2. Install Git from [git-scm.com](https://git-scm.com/downloads) if `git --version` does not work.
3. Open Terminal.
4. Move into the repository folder.
5. Install dependencies:

```bash
python3 -m pip install -r collector/requirements.txt
```

6. Optional: create a `.env` file in the repository root:

```bash
YT_API_KEY=your_youtube_api_key
```

7. Generate the feed:

```bash
python3 collector/collect.py
```

8. Preview the site:

```bash
cd docs
python3 -m http.server 8000
```

9. Open [http://localhost:8000](http://localhost:8000).

### Windows

1. Install Python 3 from [python.org](https://www.python.org/downloads/) and check "Add python.exe to PATH".
2. Install Git from [git-scm.com](https://git-scm.com/downloads).
3. Open PowerShell.
4. Move into the repository folder.
5. Install dependencies:

```powershell
py -m pip install -r collector/requirements.txt
```

6. Optional: create `.env` in the repository root:

```text
YT_API_KEY=your_youtube_api_key
```

7. Generate the feed:

```powershell
py collector/collect.py
```

8. Preview the site:

```powershell
cd docs
py -m http.server 8000
```

9. Open [http://localhost:8000](http://localhost:8000).

## How To Get A YouTube API Key

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project, for example `ai-now`.
3. Open "APIs & Services" then "Library".
4. Search for "YouTube Data API v3".
5. Click "Enable".
6. Open "APIs & Services" then "Credentials".
7. Click "Create credentials" then "API key".
8. Copy the key.
9. For local use, put it in `.env` as `YT_API_KEY=...`.
10. For GitHub Actions, add it as a repository secret named `YT_API_KEY`.

## GitHub Pages Setup

1. Push this repository to GitHub.
2. Open the repository on GitHub.
3. Open "Settings" then "Pages".
4. Under "Build and deployment", set "Source" to "GitHub Actions".
5. Open "Settings" then "Secrets and variables" then "Actions".
6. Add a repository secret named `YT_API_KEY` if you want YouTube discovery.
7. Optional: add repository variables for thresholds:
   `MIN_SUBSCRIBERS`, `MIN_VIEWS`, `MIN_UPLOADS`, `PUBLISHED_WITHIN_DAYS`.
8. Open "Actions".
9. Run "AI NOW - collect and deploy" manually once.
10. After deployment, GitHub Pages will serve the site.

## Push To GitHub For Beginners

If the repository is already connected to GitHub:

```bash
git add .
git commit -m "Create AI NOW"
git push
```

If this is a new local folder:

```bash
git init
git add .
git commit -m "Create AI NOW"
git branch -M main
git remote add origin https://github.com/otbwork/ai-now.git
git push -u origin main
```

If GitHub asks for a password, use a Personal Access Token instead of your account password:

1. Open GitHub.
2. Go to "Settings" then "Developer settings".
3. Open "Personal access tokens".
4. Create a fine-grained token for the repository.
5. Give it "Contents: Read and write".
6. Use the token when Git asks for a password.

If a tool or agent gets `403` when pushing, the GitHub App or token needs repository `contents:write` permission.

## Editing Tracked AIs

Open `collector/collect.py` and edit `TRACKED_AIS`.

Each AI entry has:

- `id`
- `name`
- `provider`
- `aliases`
- `officialRss`
- `officialLinks`

Add one object to track a new AI.

## Editing Models

Open `docs/data/models.json`.

Each model row has:

- `provider`
- `model`
- `context`
- `features`
- `pricing.input`
- `pricing.output`
- `release`
- `status`

Use `status: "needs_review"` when a value is not fully verified.
