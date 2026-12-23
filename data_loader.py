"""Data retrieval and cache.

Fetches media attention (GDELT) and search interest (Google Trends) once and
stores them as CSV files in data/. Every later run only reads those files.
"""

from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
