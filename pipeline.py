#!/usr/bin/env python3
"""
CultureLens MVP pipeline:
- Fetch Google Trends rising queries (by country)
- Fetch YouTube trending videos (by region)
- Normalize -> classify (keyword heuristic) -> summarize (TextRank-ish) -> write JSON for static site
Notes:
- Keep it zero/low-cost; swap in paid APIs later if needed.
"""
import os, sys, json, time, re, math, pathlib, datetime
from typing import List, Dict, Any
from collections import Counter, defaultdict

# --- Minimal deps (install these in your environment) ---
# pip install pytrends google-api-python-client langdetect sumy rapidfuzz
from langdetect import detect
from pytrends.request import TrendReq
from googleapiclient.discovery import build
from rapidfuzz import process, fuzz
from sumy.parsers.plaintext import PlaintextParser
from sumy.nlp.tokenizers import Tokenizer
from sumy.summarizers.text_rank import TextRankSummarizer

import yaml

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = yaml.safe_load(open(ROOT / "config.yaml", "r", encoding="utf-8"))

def now_iso():
    return datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

# ------------------------- Fetchers --------------------------
def fetch_google_trends(country_code: str, kw_limit: int = 20) -> List[Dict[str, Any]]:
    # Rising queries for the day (proxy via "today search" general interest)
    pytrends = TrendReq(hl='en-US', tz=360)
    # Use top charts via trending searches
    data = []
    try:
        trending = pytrends.trending_searches(pn=country_code.lower())
        for q in list(trending[0].values())[:kw_limit]:
            data.append({
                "source": "google_trends",
                "title": q,
                "url": f"https://www.google.com/search?q={q}",
                "meta": {}
            })
    except Exception as e:
        print(f"[WARN] Google Trends fetch failed for {country_code}: {e}")
    return data

def fetch_youtube_trending(api_key: str, region_code: str, max_results: int = 20) -> List[Dict[str, Any]]:
    data = []
    if not api_key:
        print("[INFO] YOUTUBE_API_KEY not set; skipping YouTube.")
        return data
    try:
        yt = build("youtube", "v3", developerKey=api_key, cache_discovery=False)
        req = yt.videos().list(
            part="snippet,statistics",
            chart="mostPopular",
            regionCode=region_code,
            maxResults=min(max_results, 50)
        )
        res = req.execute()
        for item in res.get("items", []):
            snippet = item.get("snippet", {})
            title = snippet.get("title", "")
            url = f"https://www.youtube.com/watch?v={item.get('id')}"
            data.append({
                "source": "youtube",
                "title": title,
                "url": url,
                "meta": {
                    "channel": snippet.get("channelTitle", ""),
                    "publishedAt": snippet.get("publishedAt", ""),
                    "categoryId": snippet.get("categoryId", ""),
                }
            })
    except Exception as e:
        print(f"[WARN] YouTube fetch failed for {region_code}: {e}")
    return data

# ---------------------- Processing ---------------------------
CATEGORY_KEYWORDS = {
    "sports": ["match","vs","league","cup","olympic","world cup","mlb","nba","soccer","football","baseball","cricket","rugby","f1","marathon","player","team"],
    "politics": ["election","policy","president","prime minister","parliament","congress","sanction","minister","government","bill","vote"],
    "entertainment": ["music","movie","drama","idol","trailer","netflix","tv","show","anime","k-pop","concert","festival","celebrity"],
    "tech": ["ai","app","software","iphone","android","google","microsoft","startup","gadget","chip","gpu","vr","ar"],
    "lifestyle": ["recipe","fashion","makeup","beauty","diet","home","family","pet","food","cafe"],
    "economy": ["inflation","stock","market","gdp","unemployment","jobs","price","trade","interest","bank"],
    "culture": ["tradition","heritage","festival","language","custom","ceremony","art","museum","history"],
    "travel": ["travel","visa","flight","airport","hotel","tourism","backpack","guide"],
    "education": ["university","college","exam","admission","scholarship","course","class"]
}

def categorize_title(title: str) -> str:
    t = title.lower()
    scores = defaultdict(int)
    for cat, kws in CATEGORY_KEYWORDS.items():
        for kw in kws:
            if kw in t:
                scores[cat] += 1
    if scores:
        return max(scores, key=scores.get)
    return "other"

def summarize_texts(titles: List[str], sent_count: int = 2) -> str:
    if not titles:
        return ""
    text = ". ".join(titles)
    parser = PlaintextParser.from_string(text, Tokenizer("english"))
    summarizer = TextRankSummarizer()
    sents = summarizer(parser.document, sent_count)
    return " ".join(str(s) for s in sents)

def detect_lang(text: str) -> str:
    try:
        return detect(text)
    except:
        return "unknown"

# ---------------------- Pipeline -----------------------------
def run_once():
    out_dir = ROOT / CONFIG["output"]["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    yt_key = os.environ.get(CONFIG["sources"]["youtube"]["api_key_env"], "")
    kw_limit = int(CONFIG["sources"]["google_trends"]["kw_limit"])
    yt_max = int(CONFIG["sources"]["youtube"]["max_results"])

    all_outputs = []
    ts = now_iso()

    for c in CONFIG["countries"]:
        code = c["code"]
        lang = c["lang"]
        country_items = []

        if CONFIG["sources"]["google_trends"]["enabled"]:
            country_items += fetch_google_trends(code, kw_limit=kw_limit)

        if CONFIG["sources"]["youtube"]["enabled"]:
            country_items += fetch_youtube_trending(yt_key, region_code=code, max_results=yt_max)

        # tag + language
        for it in country_items:
            it["category"] = categorize_title(it["title"])
            it["lang"] = detect_lang(it["title"])

        # summarize by category (top titles)
        by_cat = defaultdict(list)
        for it in country_items:
            by_cat[it["category"]].append(it["title"])

        summaries = {cat: summarize_texts(titles, sent_count=2) for cat, titles in by_cat.items()}

        payload = {
            "generatedAt": ts,
            "country": code,
            "lang": lang,
            "counts": {cat: len(v) for cat, v in by_cat.items()},
            "summaries": summaries,
            "items": country_items[:200]
        }

        out_path = out_dir / f"{code}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        all_outputs.append({"country": code, "file": str(out_path)})

    index_path = out_dir / "index.json"
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump({"generatedAt": ts, "countries": [o["country"] for o in all_outputs]}, f, indent=2)

    print(f"[DONE] Wrote {len(all_outputs)} country files to {out_dir}")

if __name__ == "__main__":
    run_once()
