"""Datenabruf und Cache.

Holt Medienaufmerksamkeit (GDELT) und Suchinteresse (Google Trends) einmalig
ab und speichert sie als CSV in data/. Danach wird nur noch die CSV gelesen.
"""

from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
