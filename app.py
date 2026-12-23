"""Einstiegspunkt: `python app.py` startet das Dashboard."""

from dash import Dash, html

app = Dash(__name__, title="Public AI Impression")

app.layout = html.Main(
    [
        html.H1("KI in Deutschland: Medien und Suchinteresse"),
        html.P("Das Dashboard ist noch im Aufbau."),
    ]
)

if __name__ == "__main__":
    app.run(debug=False)
