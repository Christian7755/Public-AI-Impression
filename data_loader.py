"""Data retrieval, cleaning and cache.

The dashboard only reads the CSV files in data/ (see the `load_*` functions), so it
starts offline. Newer data is optional:

    python data_loader.py --update             # add the news days since the last download
    python data_loader.py --trends FILE.csv    # read Google Trends exports (one or more)
    python data_loader.py --refresh            # download all news data again

News data comes from the GDELT DOC 2.0 API. Google Trends has no open API, so
its values are exported by hand (see README).
"""

import argparse
import csv
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).parent / "data"
NEWS_CSV = DATA_DIR / "gdelt_daily.csv"
TRENDS_CSV = DATA_DIR / "trends_weekly.csv"
PROVIDER_TRENDS_CSV = DATA_DIR / "provider_trends_weekly.csv"
TONE_CSV = DATA_DIR / "gdelt_tone_daily.csv"
EVENTS_CSV = DATA_DIR / "events.csv"  # chosen by hand, one source each
METADATA_JSON = DATA_DIR / "metadata.json"
PENDING_CSV = DATA_DIR / "pending_update.csv"  # unfinished update, not used by the app

START = "2022-01-01"
END = "2026-08-31"  # GDELT has large gaps from September 2026 onwards

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
# German-language articles from outlets located in Germany. The portal
# finanznachrichten.de is left out: in September 2023 and May/June 2024 GDELT
# counted most of its articles as AI news, whatever they were about.
SCOPE = "-domainis:finanznachrichten.de sourcecountry:GM sourcelang:german"
SECONDS_BETWEEN_REQUESTS = 10  # GDELT allows one request every 5 seconds
MAX_ATTEMPTS = 40
# An update asks again for the last days, because GDELT may still have been
# collecting them. Below eight days GDELT would answer in hours instead of days.
OVERLAP_DAYS = 14
# GDELT collected little or nothing on many days from September 2026 onwards.
THIN_DAY = 0.3  # a day below this part of the usual number of articles is left out
SETTLED_DAYS = (13, 14)  # new data ends where 13 of the last 14 days are usable
MIN_SHARED_WEEKS = 52  # needed to bring a shorter Google Trends export to the cached scale

# GDELT searches machine-translated English text, hence the English terms.
# The technology terms and AI assistants have no news query: since April
# 2023 GDELT finds almost no German articles for these words any more.
AI = '"artificial intelligence"'
NEWS_QUERIES = {
    "ai": AI,
    "ai_work": f"{AI} (jobs OR employees OR workplace)",
    "ai_education": f"{AI} (school OR teachers OR students)",
    "ai_regulation": f"{AI} (regulation OR law OR legislation)",
    "ai_health": f"{AI} (hospital OR doctors OR medicine OR patients)",
    # Less precise: "images" and "photos" can also come from picture credits.
    "ai_images": f"{AI} (images OR deepfake OR deepfakes OR photos)",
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
    "ai_health": "ki medizin + ki gesundheit + ki arzt + ki pflege",
    "ai_images": "ki bilder + ki bild + ki bildgenerator",
    "chatgpt": "chatgpt",
    "generative_ai": "generative ki + generative ai",
    "machine_learning": "machine learning",
    "ai_agents": "ki agent + ki agenten",
    "claude": "claude",
    "gemini": "gemini",
    "copilot": "copilot",
    "deepseek": "deepseek",
    "perplexity": "perplexity",
    "grok": "grok",
    "qwen": "qwen",
    # Unrelated terms that show whether a shift is specific to AI.
    "control_recipe": "rezept",
    "control_project_management": "project management",
}

# All providers were exported in one query, so they share one scale (100 = highest
# ChatGPT week). It differs from the scale of the topic "chatgpt" above.
PROVIDER_TERMS = {
    "chatgpt": "chatgpt",
    "claude": "claude",
    "gemini": "gemini",
    "deepseek": "deepseek",
    "qwen": "qwen",
}


def fetch_timeline(query: str, mode: str, start: str = START, end: str = END) -> pd.DataFrame:
    """Return one daily GDELT timeline with columns date, value (and norm).

    GDELT often answers "429 Too Many Requests" or drops the connection, even
    at a slow pace, so failed requests are repeated with a growing pause.
    """
    params = {
        "query": f"{query} {SCOPE}".strip(),
        "mode": mode,
        "format": "json",
        "startdatetime": start.replace("-", "") + "000000",
        "enddatetime": end.replace("-", "") + "235959",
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
        if not timeline or not timeline[0].get("data"):
            raise ValueError(f"GDELT returned no data for {query!r}")
        frame = pd.DataFrame(timeline[0]["data"])
        frame["date"] = pd.to_datetime(frame["date"], format="%Y%m%dT%H%M%SZ")
        return frame
    raise RuntimeError(f"GDELT failed {MAX_ATTEMPTS} times for {query!r} ({problem})")


def fetch_topic(topic: str) -> pd.DataFrame:
    """Return the tidy daily news series of one topic."""
    frame = fetch_timeline(NEWS_QUERIES[topic], "timelinevolraw", end=load_metadata()["end"])
    frame = frame.rename(columns={"value": "articles"})
    frame.insert(1, "topic", topic)
    return frame[["date", "topic", "articles"]]


def fetch_tone() -> pd.DataFrame:
    """Return the daily average tone of AI coverage (below 0 = negative)."""
    frame = fetch_timeline(AI, "timelinetone", end=load_metadata()["end"])
    return frame.rename(columns={"value": "tone"})[["date", "tone"]]


def _save(frame: pd.DataFrame, path: Path) -> None:
    """Replace a CSV in one step, so an interruption never leaves half a file."""
    temporary = path.with_suffix(".tmp")
    frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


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
        _save(news, NEWS_CSV)
        _write_metadata(f"news:{topic}")
    if refresh or not TONE_CSV.exists():
        print("tone: downloading ...", flush=True)
        tone = fetch_tone()
        tone["date"] = tone["date"].dt.strftime("%Y-%m-%d")
        _save(tone, TONE_CSV)
        _write_metadata("news:tone")


def extend_news(until: str | None = None) -> None:
    """Add the news days since the last download, up to and including `until`.

    Every finished series goes to PENDING_CSV first. The cached files change only
    when all series are there, so a cancelled update leaves them untouched and the
    next one continues where it stopped.
    """
    news, tone = pd.read_csv(NEWS_CSV), pd.read_csv(TONE_CSV)
    last = date.fromisoformat(news["date"].max())
    pending = _read(PENDING_CSV, ["until", "date", "series", "value"])
    if until is None:  # today is not over yet, so stop yesterday
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        until = yesterday if pending.empty else pending["until"].iloc[0]
    if date.fromisoformat(until) <= last:
        print(f"The news data already reaches {last}.")
        return
    pending = pending[pending["until"] == until]
    start = (last - timedelta(days=OVERLAP_DAYS - 1)).isoformat()

    queries = {topic: (query, "timelinevolraw") for topic, query in NEWS_QUERIES.items()}
    queries["tone"] = (AI, "timelinetone")
    for series, (query, mode) in queries.items():
        if series in set(pending["series"]):
            print(f"{series}: already downloaded")
            continue
        print(f"{series}: downloading {start} to {until} ...", flush=True)
        fresh = fetch_timeline(query, mode, start, until)[["date", "value"]]
        fresh["date"] = fresh["date"].dt.strftime("%Y-%m-%d")
        if fresh["date"].duplicated().any():
            raise ValueError(f"GDELT did not return daily values for {series!r}")
        pending = pd.concat([pending, fresh.assign(until=until, series=series)], ignore_index=True)
        _save(pending, PENDING_CSV)

    totals = pending[pending["series"] == ALL_ARTICLES].set_index("date")["value"]
    usual = news[news["topic"] == ALL_ARTICLES].set_index("date")["articles"].tail(365).median()
    days, end = usable_days(totals, usual, last, until)
    if end <= last:
        PENDING_CSV.unlink()
        print(f"GDELT is too incomplete after {last}. Nothing was changed.")
        return
    pending = pending[pending["date"].isin(days)]
    counts = pending[pending["series"] != "tone"]
    counts = counts.rename(columns={"series": "topic", "value": "articles"})
    counts["articles"] = counts["articles"].astype(int)
    tones = pending[pending["series"] == "tone"].rename(columns={"value": "tone"})
    news = pd.concat([news, counts[["date", "topic", "articles"]]])
    news = news.drop_duplicates(["date", "topic"], keep="last")
    order = {topic: position for position, topic in enumerate(NEWS_QUERIES)}
    news = news.sort_values(["topic", "date"],
                            key=lambda col: col.map(order) if col.name == "topic" else col)
    tone = pd.concat([tone, tones[["date", "tone"]]]).drop_duplicates("date", keep="last")
    _save(tone.sort_values("date"), TONE_CSV)
    _save(news, NEWS_CSV)
    for series in queries:
        _write_metadata(f"news:{series}", end=end.isoformat())
    PENDING_CSV.unlink()
    added = sum(day > last.isoformat() for day in days)
    print(f"The news data now ends on {end} instead of {last}; {(end - last).days - added} days in "
          "between are too incomplete and stay empty.")
    if end.isoformat() < until:
        print(f"Later days up to {until} are too incomplete and were left out.")


def usable_days(totals: pd.Series, usual: float, last: date, until: str) -> tuple[set, date]:
    """Return the days to keep and the new last day of the data.

    A day on which GDELT hardly collected anything would look like a drop in
    coverage. Such days stay empty, and the data ends before a longer thin phase.
    """
    good = {day for day, count in totals.items() if count >= THIN_DAY * usual}
    needed, window = SETTLED_DAYS
    end = date.fromisoformat(until)
    while end > last:
        recent = [(end - timedelta(days=back)).isoformat() for back in range(window)]
        if recent[0] in good and sum(day in good for day in recent) >= needed:
            break
        end -= timedelta(days=1)
    return {day for day in good if day <= end.isoformat()}, end


def read_trends_export(path: Path) -> tuple[str, pd.Series]:
    """Return topic and weekly values of a CSV exported from Google Trends."""
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = [row for row in csv.reader(file) if len(row) == 2]
    if len(rows) < 2:
        raise ValueError(f"{path}: not a Google Trends export with exactly one search term")
    term, _, region = rows[0][1].partition(":")
    if not any(name in region for name in ("Deutschland", "Germany")):
        raise ValueError(f"{path}: the export must be for Germany, not {region.strip() or '?'}")
    topics = {" ".join(terms.split()).lower(): topic for topic, terms in SEARCH_TERMS.items()}
    topic = topics.get(" ".join(term.split()).lower())
    if topic is None:
        raise ValueError(f"{path}: unknown search term {term!r}, see SEARCH_TERMS")
    weeks = pd.to_datetime([row[0] for row in rows[1:]], format="%Y-%m-%d")
    values = pd.Series([float(row[1].replace("<1", "0")) for row in rows[1:]], index=weeks)
    if len(weeks) < 2 or set(weeks[1:] - weeks[:-1]) != {pd.Timedelta(days=7)}:
        raise ValueError(f"{path}: weekly values needed. Choose a period of less than five years.")
    if weeks[0].day_name() != "Sunday":
        raise ValueError(f"{path}: the weeks must start on Sunday")
    return topic, values[weeks + pd.Timedelta(days=7) <= pd.Timestamp(date.today())]


def merge_trends(cached: pd.Series, fresh: pd.Series) -> pd.Series:
    """Combine a new export with the cached weeks of the same topic.

    Google scales every export to its own peak, so new weeks cannot simply be
    appended. An export of the whole period replaces the cached one. For a shorter
    one, the shared weeks give the factor between both scales.
    """
    if fresh.empty or fresh.index[-1] < cached.index[-1]:
        raise ValueError("the export ends before the cached data")
    if fresh.index[0] <= cached.index[0]:
        return fresh[fresh.index >= cached.index[0]].round().astype(int)
    shared = cached.index.intersection(fresh.index)
    if len(shared) < MIN_SHARED_WEEKS or fresh[shared].sum() == 0:
        raise ValueError(f"the export must share at least {MIN_SHARED_WEEKS} weeks with the cache")
    factor = cached[shared].sum() / fresh[shared].sum()
    new = fresh[fresh.index > cached.index[-1]] * factor
    merged = pd.concat([cached.astype(float), new])
    return (merged / merged.max() * 100).round().astype(int)


def import_trends(paths: list[Path]) -> None:
    """Read Google Trends exports; the cache changes only if all of them are valid."""
    trends = load_trends()
    for path in paths:
        topic, fresh = read_trends_export(path)
        cached = trends[trends["topic"] == topic].set_index("week_start")["search_index"]
        try:
            merged = merge_trends(cached, fresh)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        rows = pd.DataFrame({"week_start": merged.index, "topic": topic,
                             "search_index": merged.to_numpy()})
        position = trends.index[trends["topic"] == topic][0]
        others = trends[trends["topic"] != topic]
        trends = pd.concat([others[others.index < position], rows, others[others.index > position]],
                           ignore_index=True)
        print(f"{topic}: {merged.index[0]:%Y-%m-%d} to {merged.index[-1]:%Y-%m-%d}")
    ends = trends.groupby("topic")["week_start"].max()
    _save(trends.assign(week_start=trends["week_start"].dt.strftime("%Y-%m-%d")), TRENDS_CSV)
    _write_metadata("search")
    older = sorted(ends[ends < ends.max()].index)
    if older:
        print(f"These topics still end earlier, export them too: {', '.join(older)}")


def _write_metadata(series: str, end: str | None = None) -> None:
    """Remember when a series was downloaded and, for news, the last day."""
    metadata = load_metadata()
    metadata["retrieved"][series] = date.today().isoformat()
    if end:
        metadata["end"] = end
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


def load_provider_trends() -> pd.DataFrame:
    """Return weekly searches per AI provider on one scale, columns as in load_trends."""
    return pd.read_csv(PROVIDER_TRENDS_CSV, parse_dates=["week_start"])


def load_events() -> pd.DataFrame:
    """Return key AI events in order of time: date, provider, event, source."""
    return pd.read_csv(EVENTS_CSV, parse_dates=["date"]).sort_values("date", ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Update the cached data (optional).")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--update", action="store_true", help="add the newest news days")
    action.add_argument("--trends", nargs="+", type=Path, metavar="FILE",
                        help="read Google Trends exports")
    action.add_argument("--refresh", action="store_true", help="download all news again")
    parser.add_argument("--until", type=lambda text: date.fromisoformat(text).isoformat(),
                        metavar="YYYY-MM-DD", help="last day for --update (default: yesterday)")
    options = parser.parse_args()
    if options.until and not options.update:
        parser.error("--until needs --update")
    try:
        if options.update:
            extend_news(options.until)
        elif options.trends:
            import_trends(options.trends)
        else:
            update_cache(options.refresh)
    except KeyboardInterrupt:
        raise SystemExit("\nCancelled. Run the same command again to continue.") from None
    except (ValueError, RuntimeError, OSError) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
