"""Entry point: `python app.py` starts the dashboard."""

from dash import Dash, html

app = Dash(__name__, title="Public AI Impression")

app.layout = html.Main(
    [
        html.H1("AI in Germany: media and search interest"),
        html.P("This dashboard is still under construction."),
    ]
)

if __name__ == "__main__":
    app.run(debug=False)
