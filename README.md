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
5. Do sub-topics such as AI at work or in education behave differently?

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
- **Search only:** ChatGPT, generative AI and machine learning have no news series, because GDELT finds almost no German articles for these words since April 2023.
- **Events:** `data/events.csv` lists key AI events with sources. They were chosen by hand and can be shown in the charts; an event next to a spike is no proof of a cause.
- Correlation does not show causation, and searching for a topic is not an opinion about it.

`python data_loader.py --refresh` downloads the news data again. GDELT rejects many requests, so this can take an hour or more.

License: [MIT](LICENSE)
