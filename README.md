# Public AI Impression

How are news coverage of artificial intelligence and public search interest in it related in Germany? This project compares news data (GDELT) with search data (Google Trends) in an interactive Dash dashboard.

**Scope:** Germany, 1 January 2022 to 31 August 2026. The data is a snapshot from 23 December 2026, not a live feed.

## Run

```
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050 in your browser. No account or key is needed; all data is in `data/`.

## Research questions

1. How did media coverage and search interest develop?
2. Do both move together, in levels and in month-to-month changes?
3. Does one side move first?
4. When did attention jump, and did both sides react?
5. Do sub-topics such as AI at work, in education or in medicine behave differently?
6. Which AI assistants do people search for? (searches only)

Each question has its own tab. Topic, period and resolution can be changed for all of them.

## Structure

| Path | Content |
| --- | --- |
| `app.py` | dashboard, entry point |
| `figures.py` | charts |
| `analysis.py` | calculations |
| `data_loader.py` | data retrieval and cache |
| `data/` | cached data (CSV) |
| `assets/` | CSS |

## Data and limits

- **News:** [GDELT DOC 2.0 API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/), German-language articles from outlets in Germany. The measure is articles on a topic per 1,000 articles of these outlets.
- **Searches:** [Google Trends](https://trends.google.com/trends/), web search in Germany, read manually because there is no open API. Values are relative (0-100), not absolute numbers.
- **Period:** GDELT is incomplete from September 2026 onwards and has no data from 15 June to 1 July 2025.
- **Excluded portal:** GDELT wrongly counted most articles of finanznachrichten.de as AI news for several weeks, so the portal is left out.
- **Google Trends shift:** From 26 October 2025, unrelated English terms jump in step with "machine learning". The dashboard can stop before that date.
- **AI images:** The news query is less precise than the others, because "images" and "photos" can also come from picture credits.
- **Search only:** Technology terms (such as generative AI or AI agents) and AI assistants (ChatGPT, Claude, Gemini, Copilot, DeepSeek, Perplexity, Grok, Qwen) have no news series. For ChatGPT, generative AI and machine learning, GDELT finds almost no German articles since April 2023.
- **AI providers:** ChatGPT, Claude, Gemini, DeepSeek and Qwen come from one Google Trends query and share one scale (100 = highest ChatGPT week). The data runs to 19 December 2026. "Claude" and "Gemini" have other meanings too, which made up about 1 point before the products existed.
- **Events:** `data/events.csv` lists key AI events by provider with sources. They were chosen by hand and can be shown in the charts; an event next to a spike is no proof of a cause.
- Correlation does not show causation, and searching for a topic is not an opinion about it.

## Newer data (optional)

The dashboard never downloads anything itself. To add newer data:

- **News:** `python data_loader.py --update` adds the days since the last download, up to yesterday or to `--until YYYY-MM-DD`. GDELT rejects many requests, so this can take a while. A cancelled update leaves the data untouched and continues on the next run. Days on which GDELT collected almost nothing stay empty, and the data ends before a longer incomplete phase, so gaps do not look like a drop in coverage.
- **Searches:** In Google Trends, choose Germany and web search, enter one term from `SEARCH_TERMS` in `data_loader.py`, select a period of less than five years that ends today, and export the CSV. Then run `python data_loader.py --trends FILE.csv` (several files are possible). Google scales every export to its own peak, so the script converts new weeks to the existing scale using the shared weeks. This is an approximation.

Restart the app afterwards. To undo an update that is not committed, run `git restore data/gdelt_daily.csv data/gdelt_tone_daily.csv data/trends_weekly.csv data/metadata.json`. `python data_loader.py --refresh` downloads all news again, which can take an hour or more.

License: [MIT](LICENSE)
