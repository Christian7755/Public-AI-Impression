# Public AI Impression

How are news coverage of artificial intelligence and public search interest in it related in Germany? This project compares news data (GDELT) with search data (Google Trends) from 2022 onwards in an interactive Dash dashboard.

**Status:** work in progress, data and analysis to follow.

## Run

```
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050 in your browser.

## Structure

| Path | Content |
| --- | --- |
| `app.py` | dashboard, entry point |
| `data_loader.py` | data retrieval and cache |
| `analysis.py` | analysis |
| `data/` | cached data (CSV) |
| `assets/` | CSS and images |

License: [MIT](LICENSE)
