"""Calculations behind the research questions (no retrieval, no interface).

Definitions used throughout the project:

* media share    = articles on a topic per 1,000 articles of the same German
                   outlets, so that swings in GDELT's collection cancel out.
* search index   = Google Trends value (0-100, relative to the topic's peak).
* changes        = difference to the previous month or week. Two series that
                   both simply grow always correlate, so changes are the
                   stricter test.
* lag > 0        = media coverage moves first, search follows `lag` periods later.
"""

import numpy as np
import pandas as pd
from scipy import stats

from data_loader import ALL_ARTICLES

FREQUENCIES = {"monthly": "MS", "weekly": "W-SUN"}
MIN_COVERAGE = 0.5  # drop periods for which GDELT has under half of the days
MIN_PERIODS = 8  # fewest pairs for a correlation

# From this week on, unrelated English search terms ("project management") rise
# in step with "machine learning" in Germany, so the shift is not about AI.
SEARCH_SHIFT = pd.Timestamp("2025-10-26")


def _period_start(dates: pd.Series, frequency: str) -> pd.Series:
    """Map days to the first day of their month or (Sunday-based) week."""
    if frequency == "monthly":
        return dates.dt.to_period("M").dt.start_time
    return dates - pd.to_timedelta((dates.dt.day_of_week + 1) % 7, unit="D")


def _days_in_period(starts: pd.Index, frequency: str) -> np.ndarray:
    return starts.days_in_month.to_numpy() if frequency == "monthly" else np.full(len(starts), 7)


def media_share(news: pd.DataFrame, topic: str, frequency: str = "monthly") -> pd.Series:
    """Return the media share of a topic per period; thin periods are NaN."""
    if topic not in set(news["topic"]):  # topics with search data only
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]), name="media")
    counts = news.pivot(index="date", columns="topic", values="articles")
    days = counts[[topic, ALL_ARTICLES]].dropna().reset_index()
    grouped = days.groupby(_period_start(days["date"], frequency))
    totals = grouped[[topic, ALL_ARTICLES]].sum()
    share = totals[topic] / totals[ALL_ARTICLES] * 1000
    full_index = pd.date_range(share.index.min(), share.index.max(), freq=FREQUENCIES[frequency])
    days_seen = grouped.size().reindex(full_index, fill_value=0)
    enough = days_seen.to_numpy() / _days_in_period(full_index, frequency) >= MIN_COVERAGE
    return share.reindex(full_index).where(enough).rename("media")


def search_interest(trends: pd.DataFrame, topic: str, frequency: str = "monthly") -> pd.Series:
    """Return search interest per period.

    Weeks can span two months. Each week therefore counts for its seven days,
    and a month is the mean of its days.
    """
    weeks = trends[trends["topic"] == topic].set_index("week_start")["search_index"]
    if frequency == "weekly":
        return weeks.asfreq("W-SUN").astype(float).rename("search")
    days = weeks.reindex(pd.date_range(weeks.index.min(), weeks.index.max() + pd.Timedelta(days=6)))
    months = days.ffill().resample("MS")
    complete = months.size() == months.size().index.days_in_month
    return months.mean().where(complete).rename("search")


def search_by_provider(trends: pd.DataFrame, frequency: str, start, end) -> pd.DataFrame:
    """Return the searches for all AI providers, one column each, on their common scale."""
    frame = pd.DataFrame({provider: search_interest(trends, provider, frequency)
                          for provider in trends["topic"].unique()})
    lengths = pd.to_timedelta(_days_in_period(frame.index, frequency) - 1, unit="D")
    return frame[(frame.index >= start) & (frame.index + lengths <= end)].dropna()


def combine(news: pd.DataFrame, trends: pd.DataFrame, topic: str, frequency: str = "monthly",
            start=None, end=None) -> pd.DataFrame:
    """Return both series of a topic side by side for the selected dates."""
    frame = pd.concat(
        [media_share(news, topic, frequency), search_interest(trends, topic, frequency)],
        axis=1, sort=True,
    )
    first, last = news["date"].min(), news["date"].max()
    start = max(pd.Timestamp(start or first), first)
    end = min(pd.Timestamp(end or last), last)
    # Keep only periods that lie completely inside the selected dates.
    lengths = pd.to_timedelta(_days_in_period(frame.index, frequency) - 1, unit="D")
    return frame[(frame.index >= start) & (frame.index + lengths <= end)]


def to_index(frame: pd.DataFrame) -> pd.DataFrame:
    """Scale every column so that its highest value is 100."""
    return frame / frame.max() * 100


def changes(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the change to the previous period (gaps stay gaps)."""
    return frame.diff()


def correlate(frame: pd.DataFrame) -> dict:
    """Return Pearson and Spearman correlation of media and search."""
    pairs = frame[["media", "search"]].dropna()
    result = {"n": len(pairs), "pearson": np.nan, "pearson_p": np.nan,
              "spearman": np.nan, "spearman_p": np.nan}
    if len(pairs) < MIN_PERIODS or (pairs.nunique() < 2).any():
        return result
    pearson = stats.pearsonr(pairs["media"], pairs["search"])
    spearman = stats.spearmanr(pairs["media"], pairs["search"])
    result.update(pearson=pearson.statistic, pearson_p=pearson.pvalue,
                  spearman=spearman.statistic, spearman_p=spearman.pvalue)
    return result


def lag_correlation(frame: pd.DataFrame, max_lag: int = 6, method: str = "pearson") -> pd.DataFrame:
    """Correlate media with search shifted by -max_lag..max_lag periods.

    `band` is the approximate 95 % range for unrelated, non-trending series.
    """
    rows = []
    for lag in range(-max_lag, max_lag + 1):
        shifted = pd.DataFrame({"media": frame["media"], "search": frame["search"].shift(-lag)})
        result = correlate(shifted)
        n = result["n"]
        rows.append({"lag": lag, "correlation": result[method], "n": n,
                     "band": 1.96 / np.sqrt(n) if n else np.nan})
    return pd.DataFrame(rows)


def find_spikes(series: pd.Series, window: int = 9, threshold: float = 3.5) -> pd.DataFrame:
    """Return periods far above their surroundings.

    Every value is compared with the median of the window centred on it. The
    distance is measured in median absolute deviations of all distances (a
    robust z-score), so the spikes themselves barely influence the limit.
    """
    centre = series.rolling(window, center=True, min_periods=window // 2 + 1).median()
    # Series that grow also fluctuate more, hence relative distances. The floor
    # keeps values near zero from producing huge ratios.
    floor = series.max() * 0.05
    distance = (series - centre) / centre.clip(lower=floor)
    spread = (distance - distance.median()).abs().median() * 1.4826
    # Search values are whole numbers and often do not move at all. The spread
    # could then be 0, so it is never taken to be below 3 %.
    spread = max(spread, 0.03) if pd.notna(spread) else np.nan
    score = (distance - distance.median()) / spread
    # Rounded search values around 5 would otherwise flag a step of one point.
    found = (score > threshold) & (series - centre > floor)
    return pd.DataFrame({"value": series[found], "score": score[found]})


def compare_topics(news: pd.DataFrame, trends: pd.DataFrame, topics: list[str],
                   frequency: str = "monthly", **selection) -> pd.DataFrame:
    """Return growth, volatility and correlations of several topics.

    * growth     = mean of the last 12 months / mean of the first 12 months;
                   NaN if the topic hardly existed at first
    * volatility = typical size of a change relative to the mean level (%)
    """
    year = 12 if frequency == "monthly" else 52
    rows = []
    for topic in topics:
        frame = combine(news, trends, topic, frequency, **selection)
        row = {"topic": topic}
        for name in ("media", "search"):
            series = frame[name]
            base = series.head(year).mean()
            row[f"{name}_growth"] = (series.tail(year).mean() / base
                                      if base > series.max() * 0.02 else np.nan)
            # Some topics had no searches at all in 2022, so the mean can be 0.
            mean = series.mean()
            row[f"{name}_volatility"] = (series.diff().std() / mean * 100
                                         if mean > 0 else np.nan)
        levels, steps = correlate(frame), correlate(changes(frame))
        row.update(n=levels["n"], level_r=levels["pearson"], level_rho=levels["spearman"],
                   change_r=steps["pearson"], change_rho=steps["spearman"],
                   change_p=steps["pearson_p"])
        rows.append(row)
    return pd.DataFrame(rows)


def linear_trend(series: pd.Series) -> dict:
    """Return slope per year and R² of a straight line through the series."""
    values = series.dropna()
    if len(values) < 3:
        return {"slope_per_year": np.nan, "r_squared": np.nan}
    years = (values.index - values.index[0]).days / 365.25
    fit = stats.linregress(years, values)
    return {"slope_per_year": fit.slope, "r_squared": fit.rvalue**2}


def monthly_tone(tone: pd.DataFrame) -> pd.Series:
    """Return the average tone of AI coverage per month."""
    grouped = tone.groupby(_period_start(tone["date"], "monthly"))["tone"]
    share = grouped.size() / grouped.size().index.days_in_month
    return grouped.mean().where(share >= MIN_COVERAGE).asfreq("MS").rename("tone")
