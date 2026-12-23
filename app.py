"""Entry point: `python app.py` starts the dashboard at http://127.0.0.1:8050."""

import pandas as pd
from dash import Dash, Input, Output, dash_table, dcc, html

import analysis
import data_loader
import figures

GROUPS = {
    "Themes": {
        "ai": "AI in general",
        "ai_work": "AI at work",
        "ai_education": "AI in education",
        "ai_regulation": "AI regulation",
        "ai_health": "AI in medicine",
        "ai_images": "AI images",
    },
    "Technology": {
        "generative_ai": "Generative AI",
        "machine_learning": "Machine learning",
        "ai_agents": "AI agents",
    },
    "AI assistants": {
        "chatgpt": "ChatGPT",
        "claude": "Claude",
        "gemini": "Gemini",
        "copilot": "Copilot",
        "deepseek": "DeepSeek",
        "perplexity": "Perplexity",
        "grok": "Grok",
        "qwen": "Qwen",
    },
}
LABELS = {topic: label for group in GROUPS.values() for topic, label in group.items()}
PROVIDER_LABELS = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini",
                   "deepseek": "DeepSeek", "qwen": "Qwen"}
CLEANING = {"shift": "Stop before the Google Trends shift (26 Oct 2025)"}

NEWS = data_loader.load_news()
TRENDS = data_loader.load_trends()
PROVIDER_TRENDS = data_loader.load_provider_trends()
TONE = data_loader.load_tone()
METADATA = data_loader.load_metadata()
EVENTS = data_loader.load_events()
PROVIDERS = sorted(EVENTS["provider"].unique(), key=lambda name: (name == "Other", name))
TOPICS = [topic for topic in LABELS if topic in set(NEWS["topic"]) & set(TRENDS["topic"])]
MONTHS = pd.date_range(NEWS["date"].min().replace(day=1), NEWS["date"].max(), freq="MS")


# --- Selection and wording ---------------------------------------------------

def select(topic, frequency, months, cleaning) -> pd.DataFrame:
    """Return the combined series for the state of the controls."""
    return analysis.combine(NEWS, TRENDS, topic, frequency, **selection(months, cleaning))


def selection(months, cleaning) -> dict:
    """Translate slider and checkboxes into arguments for the analysis."""
    end = MONTHS[months[1]] + pd.offsets.MonthEnd(0)
    if "shift" in cleaning:
        end = min(end, analysis.SEARCH_SHIFT - pd.Timedelta(days=1))
    return {"start": MONTHS[months[0]], "end": end}


def count_articles(topic, chosen) -> int:
    """Count the articles behind a topic, as a measure of reliability."""
    news = NEWS[(NEWS["topic"] == topic) & NEWS["date"].between(chosen["start"], chosen["end"])]
    return int(news["articles"].sum())


def provider_selection(months, cleaning) -> dict:
    """Like `selection`, but the full slider reaches the end of the provider data."""
    chosen = selection(months, cleaning)
    if months[1] == len(MONTHS) - 1 and "shift" not in cleaning:
        chosen["end"] = PROVIDER_TRENDS["week_start"].max() + pd.Timedelta(days=6)
    return chosen


def shown_events(providers, chosen) -> pd.DataFrame | None:
    """Return the selected events numbered from 1, or None without a provider."""
    if not providers:
        return None
    events = EVENTS[EVENTS["provider"].isin(providers)
                    & EVENTS["date"].between(chosen["start"], chosen["end"])]
    return events.reset_index(drop=True).rename(index=lambda i: i + 1)


def event_list(events) -> html.Div | None:
    """List the numbered events with their sources below a chart."""
    if events is None:
        return None
    if events.empty:
        return html.P("No key events for this selection.")
    return html.Div([
        html.H3("Key events"),
        html.Ul([
            html.Li([html.B(str(number)), f"{event['date']:%d %b %Y}: {event['event']} (",
                     html.A("source", href=event["source"], target="_blank"), ")"])
            for number, event in events.iterrows()
        ], className="events"),
        html.P("The events were chosen by hand for their general relevance. An event next to a "
               "spike does not prove that it caused the spike. In the monthly view, a value "
               "stands at the start of its month, so the weekly view compares dates better."),
    ])


def number(value, digits=2, signed=False) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{value:+.{digits}f}" if signed else f"{value:.{digits}f}"


def p_text(p) -> str:
    if pd.isna(p):
        return "too few values"
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def strength(r) -> str:
    if pd.isna(r):
        return "no measurable"
    size = "strong" if abs(r) >= 0.7 else "moderate" if abs(r) >= 0.4 else "weak"
    if abs(r) < 0.1:
        return "practically no"
    return f"a {size} {'positive' if r > 0 else 'negative'}"


def growth_text(value) -> str:
    return "from near 0" if pd.isna(value) else f"{value:.1f}×"


def tile(title: str, value: str, note: str) -> html.Div:
    return html.Div([html.Span(title), html.Strong(value), html.Small(note)], className="tile")


def reading(*sentences: str) -> html.P:
    return html.P([html.B("Reading the result: "), " ".join(sentences)], className="reading")


def table(rows: pd.DataFrame) -> dash_table.DataTable:
    return dash_table.DataTable(
        rows.to_dict("records"),
        [{"name": column, "id": column} for column in rows.columns],
        style_as_list_view=True,
        style_table={"overflowX": "auto"},
        style_cell={"fontFamily": "system-ui, Segoe UI, sans-serif", "fontSize": 13, "padding": "7px 10px",
                    "textAlign": "left"},
        style_header={"fontWeight": 600, "backgroundColor": "#f6f6f4"},
        page_size=20,
    )


def graph(figure) -> dcc.Graph:
    return dcc.Graph(figure=figure, config={"displaylogo": False})


# --- Layout ------------------------------------------------------------------

def control(label: str, component) -> html.Div:
    return html.Div([html.Label(label), component], className="control")


def radio(component_id: str, options: dict, value: str) -> dcc.RadioItems:
    return dcc.RadioItems(options, value, id=component_id, inline=True, className="radio")


def scope_note() -> html.P:
    retrieved = sorted(set(METADATA["retrieved"].values()))
    period = f"{NEWS['date'].min():%d %b %Y} to {NEWS['date'].max():%d %b %Y}"
    return html.P(
        [html.B("Scope: "), f"Germany only, {period}. ",
         html.B("Not live: "), f"a snapshot retrieved on {' / '.join(retrieved)}."],
        className="scope",
    )


general_controls = html.Div(
    [
        control("Topic", dcc.Dropdown({t: LABELS[t] for t in TOPICS}, TOPICS[0], id="topic",
                                      clearable=False)),
        control("Resolution", radio("frequency", {"monthly": "Monthly", "weekly": "Weekly"},
                                    "monthly")),
        html.Div(
            [
                html.Label("Period"),
                dcc.RangeSlider(
                    0, len(MONTHS) - 1, 1, value=[0, len(MONTHS) - 1], id="months",
                    marks={i: str(m.year) for i, m in enumerate(MONTHS) if m.month == 1},
                    allowCross=False, allow_direct_input=False,
                ),
                html.Small(id="period-text"),
            ],
            className="control wide",
        ),
        html.Div(
            [html.Label("Data quality"),
             dcc.Checklist(CLEANING, [], id="cleaning", className="radio")],
            className="control",
        ),
        html.Div(
            [html.Label("Show key AI events (tabs 1, 4, 5 and 6)"),
             dcc.Checklist(PROVIDERS, [], id="events", inline=True, className="radio")],
            className="control wide",
        ),
    ],
    className="controls",
)

tabs = dcc.Tabs(
    [
        dcc.Tab(label="1 Development", children=[
            html.H2("How did media coverage and search interest develop?"),
            radio("scale", {"index": "Common index", "units": "Original units"}, "index"),
            html.Div(id="development"),
        ]),
        dcc.Tab(label="2 Relationship", children=[
            html.H2("Do media coverage and search interest move together?"),
            radio("unit", {"levels": "Levels", "changes": "Changes to previous period"}, "levels"),
            html.Div(id="relationship"),
        ]),
        dcc.Tab(label="3 Timing", children=[
            html.H2("Who moves first, the media or the searchers?"),
            html.Div([
                radio("lag-unit", {"changes": "Changes", "levels": "Levels"}, "changes"),
                radio("method", {"pearson": "Pearson", "spearman": "Spearman"}, "spearman"),
                control("Largest shift", dcc.Slider(2, 12, 1, value=6, id="max-lag", allow_direct_input=False,
                                                    marks={i: str(i) for i in range(2, 13, 2)})),
            ], className="row"),
            html.Div(id="timing"),
        ]),
        dcc.Tab(label="4 Spikes", children=[
            html.H2("When did attention jump, and did both sides react?"),
            control("Sensitivity (lower = more spikes)",
                    dcc.Slider(2, 8, 0.5, value=3.5, id="threshold",
                               allow_direct_input=False,
                               marks={i: str(i) for i in range(2, 9)})),
            html.Div(id="spikes"),
        ]),
        dcc.Tab(label="5 Topics", children=[
            html.H2("Do the sub-topics behave differently?"),
            html.P("Only the themes have news data. Technology and assistants are searches only. To "
                   "compare the size of the assistants, use tab 6."),
            html.Div([
                control("Group", radio("group", [*GROUPS, "All"], "Themes")),
                control("View", radio("view", ["Lines", "Heat map"], "Lines")),
            ], className="row"),
            dcc.Dropdown(LABELS, list(GROUPS["Themes"]), id="compared", multi=True),
            html.Div(id="comparison"),
        ]),
        dcc.Tab(label="6 Providers", children=[
            html.H2("Which AI assistants do people in Germany search for?"),
            html.P("Searches only, because GDELT finds almost no German articles for ChatGPT, Gemini "
                   "or DeepSeek. The topic selection above has no effect here. With the full "
                   "period selected, this tab continues to December 2026."),
            dcc.Dropdown(PROVIDER_LABELS, list(PROVIDER_LABELS), id="assistants", multi=True),
            html.Div(id="provider-comparison"),
        ]),
        dcc.Tab(label="About the data", children=html.Div(id="about")),
    ],
    className="tabs",
)

app = Dash(__name__, title="Public AI Impression")
app.layout = html.Main(
    [
        html.H1("AI in Germany: media coverage and search interest"),
        scope_note(),
        general_controls,
        tabs,
    ]
)


# --- Callbacks ---------------------------------------------------------------

STATE = [Input("topic", "value"), Input("frequency", "value"), Input("months", "value"),
         Input("cleaning", "value")]


@app.callback(Output("period-text", "children"), Input("months", "value"),
              Input("cleaning", "value"))
def show_period(months, cleaning):
    chosen = selection(months, cleaning)
    if chosen["start"] >= chosen["end"]:
        return "The selected period contains no data."
    return f"{chosen['start']:%b %Y} to {chosen['end']:%b %Y}"


@app.callback(Output("development", "children"), *STATE, Input("scale", "value"),
              Input("events", "value"))
def show_development(topic, frequency, months, cleaning, scale, providers):
    events = shown_events(providers, selection(months, cleaning))
    frame = select(topic, frequency, months, cleaning)
    if frame.dropna().empty:
        return graph(figures.empty("No data for this selection."))
    trends = {name: analysis.linear_trend(frame[name]) for name in frame}
    summary = analysis.compare_topics(NEWS, TRENDS, [topic], frequency,
                                      **selection(months, cleaning)).iloc[0]
    peaks = frame.idxmax()
    return html.Div([
        html.Div([
            tile("Media growth", growth_text(summary["media_growth"]),
                 "last vs. first 12 months"),
            tile("Search growth", growth_text(summary["search_growth"]),
                 "last vs. first 12 months"),
            tile("Media peak", f"{peaks['media']:%b %Y}",
                 f"{frame['media'].max():.0f} per 1,000 articles"),
            tile("Search peak", f"{peaks['search']:%b %Y}",
                 f"index {frame['search'].max():.0f}"),
        ], className="tiles"),
        graph(figures.timeline(frame, scale == "index", events)),
        event_list(events),
        reading(
            f"A straight line rises by {number(trends['media']['slope_per_year'], 1, True)} "
            f"articles per 1,000 a year for the media "
            f"(R² = {number(trends['media']['r_squared'])}) and by "
            f"{number(trends['search']['slope_per_year'], 1, True)} index points a year for "
            f"searches (R² = {number(trends['search']['r_squared'])}).",
            "A high R² means steady growth, a low one means growth in jumps.",
            "Gaps are periods with too little news data."),
    ])


@app.callback(Output("relationship", "children"), *STATE, Input("unit", "value"))
def show_relationship(topic, frequency, months, cleaning, unit):
    levels = select(topic, frequency, months, cleaning)
    data = {"levels": levels, "changes": analysis.changes(levels)}
    results = {name: analysis.correlate(frame) for name, frame in data.items()}
    if results["levels"]["n"] < analysis.MIN_PERIODS:
        return graph(figures.empty("Too few periods for a correlation."))
    level, change = results["levels"], results["changes"]
    rows = pd.DataFrame([
        {"Basis": name.capitalize(), "Periods": r["n"],
         "Pearson r": number(r["pearson"]), "Pearson p": p_text(r["pearson_p"]),
         "Spearman rho": number(r["spearman"]), "Spearman p": p_text(r["spearman_p"])}
        for name, r in results.items()
    ])
    return html.Div([
        graph(figures.scatter(data[unit], unit == "changes")),
        table(rows),
        reading(
            f"The levels show {strength(level['spearman'])} relationship "
            f"(rho = {number(level['spearman'])}), the changes {strength(change['spearman'])} one "
            f"(rho = {number(change['spearman'])}).",
            "Two series that both grow correlate almost automatically, so the changes are the "
            "stricter test. The p-values assume independent periods and are too optimistic for "
            "the levels. Neither value proves that one side causes the other."),
    ])


@app.callback(Output("timing", "children"), *STATE, Input("lag-unit", "value"),
              Input("method", "value"), Input("max-lag", "value"))
def show_timing(topic, frequency, months, cleaning, unit, method, max_lag):
    frame = select(topic, frequency, months, cleaning)
    if unit == "changes":
        frame = analysis.changes(frame)
    lags = analysis.lag_correlation(frame, max_lag, method).dropna(subset="correlation")
    if lags.empty:
        return graph(figures.empty("Too few periods for a correlation."))
    best = lags.loc[lags["correlation"].idxmax()]
    period = "month" if frequency == "monthly" else "week"
    shift = int(best["lag"])
    count = f"{abs(shift)} {period}{'s' if abs(shift) != 1 else ''}"
    order = ("in the same " + period if shift == 0 else
             f"when searches follow the media by {count}" if shift > 0 else
             f"when the media follow the searches by {count}")
    clear = best["correlation"] > best["band"]
    note = ("This is above the range expected by chance." if clear else
            "This is within the range expected by chance, so there is no reliable time order.")
    if unit == "levels":
        note = ("Both series grow, so all shifts correlate and the band is far too narrow here. "
                "Use the changes to judge the time order.")
    return html.Div([
        graph(figures.lag_bars(lags, period + "s")),
        reading(f"The correlation is highest ({number(best['correlation'])}) {order}.", note,
                f"With {len(lags)} shifts tested, a single bar just outside the band can still "
                "be chance."),
    ])


@app.callback(Output("spikes", "children"), *STATE, Input("threshold", "value"),
              Input("events", "value"))
def show_spikes(topic, frequency, months, cleaning, threshold, providers):
    events = shown_events(providers, selection(months, cleaning))
    frame = select(topic, frequency, months, cleaning)
    found = {name: analysis.find_spikes(frame[name], threshold=threshold) for name in frame}
    if frame.dropna().empty:
        return graph(figures.empty("No data for this selection."))
    dates = found["media"].index.union(found["search"].index)
    rows = pd.DataFrame([
        {"Period starting": f"{day:%d %b %Y}",
         "Media": number(found["media"]["value"].get(day), 1).replace("n/a", "-"),
         "Search": number(found["search"]["value"].get(day), 1).replace("n/a", "-"),
         "Both sides": "yes" if all(day in s.index for s in found.values()) else ""}
        for day in dates
    ])
    shared = len(found["media"].index.intersection(found["search"].index))
    return html.Div([
        graph(figures.spikes(frame, found, events)),
        event_list(events),
        table(rows) if len(rows) else None,
        reading(
            f"{len(found['media'])} media and {len(found['search'])} search spikes stand out from "
            f"their surroundings; {shared} of them fall into the same period.",
            "A spike is a value far above the median of the nine periods around it. The method "
            "finds dates, not reasons. The weekly resolution shows short events best."),
    ])


@app.callback(Output("compared", "value"), Output("view", "value"), Input("group", "value"),
              prevent_initial_call=True)
def choose_group(group):
    """Fill the topic list with a group; single topics can still be added or removed."""
    topics = list(GROUPS.get(group, LABELS))
    return topics, "Lines" if len(topics) <= figures.MAX_LINES else "Heat map"


@app.callback(Output("comparison", "children"), Input("compared", "value"), Input("view", "value"),
              *STATE[1:], Input("events", "value"))
def show_comparison(topics, view, frequency, months, cleaning, providers):
    events = shown_events(providers, selection(months, cleaning))
    if not topics:
        return graph(figures.empty("Select at least one topic."))
    topics = [topic for topic in LABELS if topic in topics]
    chosen = selection(months, cleaning)
    series = {t: analysis.combine(NEWS, TRENDS, t, frequency, **chosen) for t in topics}
    if all(frame["search"].dropna().empty for frame in series.values()):
        return graph(figures.empty("No data for this selection."))
    result = analysis.compare_topics(NEWS, TRENDS, topics, frequency, **chosen)
    rows = pd.DataFrame({
        "Topic": result["topic"].map(LABELS),
        "Articles": [f"{count_articles(t, chosen):,}" if t in TOPICS else "-"
                     for t in result["topic"]],
        "Search peak": [f"{series[t]['search'].idxmax():%b %Y}" if series[t]["search"].max() > 0
                        else "-" for t in result["topic"]],
        "Media volatility (%)": result["media_volatility"].map(lambda v: number(v, 0)),
        "Search volatility (%)": result["search_volatility"].map(lambda v: number(v, 0)),
        "Levels: rho": result["level_rho"].map(number),
        "Changes: rho": result["change_rho"].map(number),
        "Periods": result["n"],
    })
    if not set(topics) & set(TOPICS):  # searches only, nothing to compare with the media
        rows = rows[["Topic", "Search peak", "Search volatility (%)"]]
    sentences = ["Volatility is the typical change between two periods in percent of the mean."]
    ranked = result.dropna(subset="change_rho").sort_values("change_rho")
    if len(ranked) > 1:
        top, low = ranked.iloc[-1], ranked.iloc[0]
        sentences.insert(0, f"Media and searches move together most closely for "
                            f"{LABELS[top['topic']]} (rho of changes {number(top['change_rho'])}) "
                            f"and least for {LABELS[low['topic']]} ({number(low['change_rho'])}).")
    caution = []
    if "ai_images" in topics:
        caution.append("The news data on AI images is less precise, because \"images\" and "
                       "\"photos\" can also come from picture credits.")
    if {"claude", "gemini"} & set(topics):
        caution.append("Claude and Gemini are also a first name and a zodiac sign, but in 2022 "
                       "those meanings reached at most 10 of 100.")
    if chosen["end"] >= analysis.SEARCH_SHIFT and set(topics) - set(TOPICS):
        caution.append("From 26 October 2025 onwards some product names and English terms move "
                       "together with unrelated words, for example in the sudden drop of mid-July "
                       "2026. Such jumps may come from Google and not from users.")
    if view == "Heat map":
        chart = figures.topic_heatmap(series, LABELS, events)
        scale = "Each row is scaled to its own maximum, so dark colours show when"
    elif len(topics) > figures.MAX_LINES:
        chart = figures.empty(f"More than {figures.MAX_LINES} lines are hard to read. "
                              "Choose fewer topics or the heat map.")
        events, scale = None, "Each topic is scaled to its own maximum, which shows when"
    else:
        chart = figures.topic_lines(series, LABELS, events)
        scale = "Each line is scaled to its own maximum, so heights show when"
    return html.Div([
        graph(chart),
        event_list(events),
        table(rows),
        reading(*sentences, f"{scale} a topic drew attention, not how large it is compared with "
                            "others.", *caution),
    ])


@app.callback(Output("provider-comparison", "children"), Input("assistants", "value"),
              *STATE[1:], Input("events", "value"))
def show_providers(assistants, frequency, months, cleaning, providers):
    if not assistants:
        return graph(figures.empty("Select at least one provider."))
    chosen = provider_selection(months, cleaning)
    frame = analysis.search_by_provider(PROVIDER_TRENDS, frequency, **chosen)
    if frame.empty:
        return graph(figures.empty("No data for this selection."))
    recent = frame.tail(12 if frequency == "monthly" else 52).mean()
    shown = [name for name in PROVIDER_LABELS if name in assistants]
    events = shown_events(providers, chosen)
    period = "%b %Y" if frequency == "monthly" else "%d %b %Y"
    rows = pd.DataFrame([
        {"Provider": PROVIDER_LABELS[name],
         "Peak index": number(frame[name].max(), 1),
         "Peak period": f"{frame[name].idxmax():{period}}" if frame[name].max() > 0 else "-",
         "Mean of last 12 months": number(recent[name], 1),
         "Compared with ChatGPT": f"{recent[name] / recent['chatgpt']:.0%}"
                                  if recent["chatgpt"] > 0 else "n/a"}
        for name in shown
    ])
    return html.Div([
        graph(figures.provider_lines(frame[shown], PROVIDER_LABELS, events)),
        event_list(events),
        table(rows),
        reading(
            "All providers share one scale, so their heights can be compared here. The values "
            "differ from the other tabs, where every search has its own scale.",
            f"The data in this tab ends on {frame.index[-1] + pd.Timedelta(days=6):%d %b %Y}."
            if frequency == "weekly" else f"The last complete month is {frame.index[-1]:%b %Y}.",
            "Claude and Gemini are also a first name and a zodiac sign; before the products "
            "existed, both stood at about 1. Part of the rise after 26 October 2025 may come from "
            "the shift in Google Trends. Qwen is close to 0 on this scale."),
    ])


@app.callback(Output("about", "children"), Input("topic", "value"))
def show_about(_topic):
    queries = pd.DataFrame([
        {"Topic": LABELS[t],
         "GDELT query": data_loader.NEWS_QUERIES.get(t, "none (GDELT finds too little)"),
         "Google Trends terms": data_loader.SEARCH_TERMS[t]}
        for t in LABELS
    ])
    parts = [
        html.H2("Where the data comes from"),
        table(queries),
        html.Ul([
            html.Li("News: GDELT DOC 2.0 API, German-language articles from outlets in Germany. "
                    "The share is relative to all articles of these outlets. GDELT reports no such "
                    "total, so it is counted with a query for the word \"the\", which nearly every "
                    "translated article contains."),
            html.Li("Searches: Google Trends, web search in Germany, manual weekly export. Values "
                    "are relative (0-100) and say nothing about absolute numbers of searches."),
            html.Li("The news query for AI images is less precise than the others, because the words "
                    "\"images\" and \"photos\" can also come from picture credits."),
            html.Li("AI providers (tab 6): one Google Trends query for "
                    + ", ".join(data_loader.PROVIDER_TERMS.values())
                    + ". 100 is the highest ChatGPT week."),
            html.Li(f"The data is a snapshot up to {NEWS['date'].max():%d %b %Y} and does not update "
                    "itself. GDELT is incomplete from September 2026 onwards."),
            html.Li("The portal finanznachrichten.de is left out. In September 2023 and May/June "
                    "2024 GDELT counted most of its articles as AI news, whatever their subject, "
                    "which tripled the apparent coverage."),
            html.Li("GDELT recorded nothing from 15 June to 1 July 2025. June 2025 is therefore "
                    "missing in the monthly view."),
        ]),
        html.H2("A jump in Google Trends that is not about AI"),
        graph(figures.control_terms(TRENDS)),
        reading("From late October 2025, the unrelated term \"project management\" jumps in step "
                "with \"machine learning\", while the everyday term \"rezept\" (recipe) does not. "
                "The rise of the English-language terms after that date therefore does not show "
                "more interest in AI."),
    ]
    if len(TONE):
        parts += [
            html.H2("Tone of AI coverage"),
            graph(figures.tone_line(analysis.monthly_tone(TONE))),
            reading("GDELT computes the tone automatically from word lists. It describes the "
                    "wording of articles, not public opinion about AI."),
        ]
    return parts


if __name__ == "__main__":
    app.run(debug=False)
