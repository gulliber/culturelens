# CultureLens MVP (Zero/Low-cost)

This is a minimal, automation-friendly prototype for CultureLens.

## What you get
- `pipeline.py`: fetches Google Trends + YouTube trending by country, classifies & summarizes, and writes JSON to `site/public/data/`.
- Static site under `site/public/` that reads JSON and renders a basic dashboard (deployable on Vercel/Cloudflare Pages).

## Quick start
1) Python 3.10+ and pip.
2) `pip install pytrends google-api-python-client langdetect sumy rapidfuzz pyyaml`
3) Set env var if using YouTube: `export YOUTUBE_API_KEY=YOUR_KEY`
4) Run: `python pipeline.py`
5) Preview the static site by serving `site/public/` (e.g., `python -m http.server -d site/public 8080`).
6) Deploy `site/public` to Vercel or Cloudflare Pages (static hosting).

### Config
Edit `config.yaml`:
- Add/remove countries (use ISO country codes compatible with Google Trends and YouTube region codes).
- Toggle sources, tweak limits, and choose translation mode.

### Notes
- Google Trends: `pytrends.trending_searches(pn='us')` etc. Names use lowercased country code.
- YouTube: free API key from Google Cloud is enough for low-volume MVP.
- Translation is set to "none" in this MVP to stay zero-cost; swap to "deepl" or "argos" later.

## Automation
Use GitHub Actions cron to run the pipeline and commit JSON outputs to main, triggering a redeploy on Vercel.

Example `.github/workflows/pipeline.yml`:
```yaml
name: CultureLens Pipeline
on:
  schedule:
    - cron: "0 */6 * * *"  # every 6 hours
  workflow_dispatch:

jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt || pip install pytrends google-api-python-client langdetect sumy rapidfuzz pyyaml
      - run: python pipeline.py
      - name: Commit data
        run: |
          git config user.email "bot@example.com"
          git config user.name "culturelens-bot"
          git add site/public/data/*.json
          git commit -m "data: update $(date -u +'%Y-%m-%dT%H:%MZ')" || echo "No changes"
          git push
```

## Legal/ToS
- Use official APIs and respect platform terms.
- This MVP avoids scraping restricted endpoints by default (YouTube API + Google Trends).

Enjoy!
