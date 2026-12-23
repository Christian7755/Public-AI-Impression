"""Data retrieval, cleaning and cache.

The dashboard only reads the CSV files in data/ (see the `load_*` functions), so it
starts offline. To download the news data again, run

    python data_loader.py             # fetch only what is missing
    python data_loader.py --refresh   # fetch everything again

News data comes from the GDELT DOC 2.0 API. Google Trends has no open API, so
its values are a manual snapshot in data/trends_weekly.csv (see README).
"""

import argparse
import json
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).parent / "data"
NEWS_CSV = DATA_DIR / "gdelt_daily.csv"
TRENDS_CSV = DATA_DIR / "trends_weekly.csv"
TONE_CSV = DATA_DIR / "gdelt_tone_daily.csv"
EVENTS_CSV = DATA_DIR / "events.csv"  # chosen by hand, one source each
METADATA_JSON = DATA_DIR / "metadata.json"

START = "2022-01-01"
END = "2026-08-31"  # GDELT has large gaps from September 2026 onwards

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
# German-language articles from outlets located in Germany. The portal
# finanznachrichten.de is left out: in September 2023 and May/June 2024 GDELT
# counted most of its articles as AI news, whatever they were about.
SCOPE = "-domainis:finanznachrichten.de sourcecountry:GM sourcelang:german"
SECONDS_BETWEEN_REQUESTS = 10  # GDELT allows one request every 5 seconds
MAX_ATTEMPTS = 40

# GDELT searches machine-translated English text, hence the English terms.
# ChatGPT, generative AI and machine learning have no news query: since April
# 2023 GDELT finds almost no German articles for these words any more.
AI = '"artificial intelligence"'
NEWS_QUERIES = {
    "ai": AI,
    "ai_work": f"{AI} (jobs OR employees OR workplace)",
    "ai_education": f"{AI} (school OR teachers OR students)",
    "ai_regulation": f"{AI} (regulation OR law OR legislation)",
}

# GDELT reports only a worldwide total. Practically every article contains
# "the" once it is translated, so this query counts all articles in the scope.
ALL_ARTICLES = "all_articles"
NEWS_QUERIES[ALL_ARTICLES] = "the"

# Google Trends search terms per topic ("+" means "or"). Region: Germany, web
# search. Each topic was exported on its own and has its own 0-100 scale.
SEARCH_TERMS = {
    "ai": "künstliche intelligenz + ki",
    "ai_work": "ki arbeit + ki job + ki jobs + ki arbeitsplatz",
    "ai_education": "ki schule + ki unterricht + ki studium + ki bildung",
    "ai_regulation": "ki gesetz + ki verordnung",
    "chatgpt": "chatgpt",
    "generative_ai": "generative ki + generative ai",
    "machine_learning": "machine learning",
    # Unrelated terms that show whether a shift is specific to AI.
    "control_recipe": "rezept",
    "control_project_management": "project management",
}


def fetch_timeline(query: str, mode: str) -> pd.DataFrame:
    """Return one daily GDELT timeline with columns date, value (and norm).

    GDELT often answers "429 Too Many Requests" or drops the connection, even
    at a slow pace, so failed requests are repeated with a growing pause.
    """
    params = {
        "query": f"{query} {SCOPE}".strip(),
        "mode": mode,
        "format": "json",
        "startdatetime": START.replace("-", "") + "000000",
        "enddatetime": END.replace("-", "") + "235959",
    }
    problem = ""
    for attempt in range(MAX_ATTEMPTS):
        time.sleep(min(SECONDS_BETWEEN_REQUESTS + 5 * attempt, 60))
        try:
            response = requests.get(API_URL, params=params, timeout=60)
        except requests.RequestException as error:
            problem = type(error).__name__
            continue
        if response.status_code == 429 or response.status_code >= 500:
            problem = f"HTTP {response.status_code}"
            continue
        response.raise_for_status()
        try:
            timeline = response.json()["timeline"]
        except (ValueError, KeyError) as error:
            # GDELT reports invalid queries as plain text with status 200.
            raise ValueError(f"GDELT rejected {query!r}: {response.text[:200]}") from error
        if not timeline:
            raise ValueError(f"GDELT returned no data for {query!r}")
        frame = pd.DataFrame(timeline[0]["data"])
        frame["date"] = pd.to_datetime(frame["date"], format="%Y%m%dT%H%M%SZ")
        return frame
    raise RuntimeError(f"GDELT failed {MAX_ATTEMPTS} times for {query!r} ({problem})")


def fetch_topic(topic: str) -> pd.DataFrame:
    """Return the tidy daily news series of one topic."""
    frame = fetch_timeline(NEWS_QUERIES[topic], "timelinevolraw")
    frame = frame.rename(columns={"value": "articles"})
    frame.insert(1, "topic", topic)
    return frame[["date", "topic", "articles"]]


def fetch_tone() -> pd.DataFrame:
    """Return the daily average tone of AI coverage (below 0 = negative)."""
    frame = fetch_timeline(AI, "timelinetone")
    return frame.rename(columns={"value": "tone"})[["date", "tone"]]


def _read(path: Path, columns: list[str]) -> pd.DataFrame:
    """Read a cached CSV, or return an empty frame if it does not exist yet."""
    if not path.exists():
        return pd.DataFrame(columns=columns)
    return pd.read_csv(path)


def update_cache(refresh: bool = False) -> None:
    """Download missing news series and save each one as soon as it arrives."""
    news = _read(NEWS_CSV, ["date", "topic", "articles"])
    cached = set() if refresh else set(news["topic"])
    for topic in NEWS_QUERIES:
        if topic in cached:
            print(f"{topic}: cached")
            continue
        print(f"{topic}: downloading ...", flush=True)
        fresh = fetch_topic(topic)
        fresh["date"] = fresh["date"].dt.strftime("%Y-%m-%d")
        news = pd.concat([news[news["topic"] != topic], fresh], ignore_index=True)
        news.to_csv(NEWS_CSV, index=False)
        _write_metadata(f"news:{topic}")
    if refresh or not TONE_CSV.exists():
        print("tone: downloading ...", flush=True)
        tone = fetch_tone()
        tone["date"] = tone["date"].dt.strftime("%Y-%m-%d")
        tone.to_csv(TONE_CSV, index=False)
        _write_metadata("news:tone")


def _write_metadata(series: str) -> None:
    """Remember when a series was downloaded."""
    metadata = load_metadata()
    metadata["retrieved"][series] = date.today().isoformat()
    METADATA_JSON.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def load_metadata() -> dict:
    """Return scope and retrieval dates of the cached data."""
    if METADATA_JSON.exists():
        return json.loads(METADATA_JSON.read_text(encoding="utf-8"))
    return {"region": "Germany", "start": START, "end": END, "retrieved": {}}


def load_news() -> pd.DataFrame:
    """Return daily news counts: date, topic, articles."""
    return pd.read_csv(NEWS_CSV, parse_dates=["date"])


def load_tone() -> pd.DataFrame:
    """Return the daily tone of AI coverage: date, tone."""
    if not TONE_CSV.exists():
        return pd.DataFrame({"date": pd.to_datetime([]), "tone": pd.Series(dtype=float)})
    return pd.read_csv(TONE_CSV, parse_dates=["date"])


def load_trends() -> pd.DataFrame:
    """Return weekly Google Trends values: week_start, topic, search_index."""
    return pd.read_csv(TRENDS_CSV, parse_dates=["week_start"])


def load_events() -> pd.DataFrame:
    """Return key AI events: date, event, source; the index numbers them from 1."""
    events = pd.read_csv(EVENTS_CSV, parse_dates=["date"]).sort_values("date", ignore_index=True)
    events.index += 1
    return events


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Update the cached news data.")
    parser.add_argument("--refresh", action="store_true", help="download everything again")
    update_cache(parser.parse_args().refresh)
