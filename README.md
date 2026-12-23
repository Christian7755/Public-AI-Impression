# Public AI Impression

Wie hängen Medienberichterstattung und Suchinteresse zu künstlicher Intelligenz in Deutschland zusammen? Das Projekt vergleicht Nachrichtendaten (GDELT) mit Suchdaten (Google Trends) ab 2022 in einem interaktiven Dash-Dashboard.

**Status:** im Aufbau, Daten und Auswertung folgen.

## Starten

```
pip install -r requirements.txt
python app.py
```

Danach http://127.0.0.1:8050 im Browser öffnen.

## Aufbau

| Pfad | Inhalt |
| --- | --- |
| `app.py` | Dashboard, Einstiegspunkt |
| `data_loader.py` | Datenabruf und Cache |
| `analysis.py` | Auswertung |
| `data/` | zwischengespeicherte Daten (CSV) |
| `assets/` | CSS und Bilder |

Lizenz: [MIT](LICENSE)
