"""Plotly figures of the dashboard."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import analysis

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e8e8e8", "#ffffff"
MEDIA, SEARCH = "#257de0", "#f47230"
SERIES = {"media": ("Media coverage", MEDIA), "search": ("Search interest", SEARCH)}
# One fixed colour per topic, so that a filter never repaints a line.
TOPIC_COLORS = {
    "ai": "#257de0",
    "ai_work": "#f47230",
    "ai_education": "#00b894",
    "ai_regulation": "#f2a600",
    "chatgpt": "#ee7fac",
    "generative_ai": "#008a17",
    "machine_learning": "#6a4ce2",
    "ai_health": "#008a17",
    "ai_images": "#6a4ce2",
    "ai_agents": "#257de0",
    "claude": "#f47230",
    "gemini": "#257de0",
    "copilot": "#00b894",
    "deepseek": "#6a4ce2",
    "perplexity": "#f2a600",
    "grok": "#666666",
    "qwen": "#008a17",
}
DASHES = ["solid", "dash", "dot"]  # for topics of different groups with the same colour
PROVIDER_COLORS = {
    "chatgpt": TOPIC_COLORS["chatgpt"],
    "claude": TOPIC_COLORS["claude"],
    "gemini": TOPIC_COLORS["gemini"],
    "deepseek": TOPIC_COLORS["deepseek"],
    "qwen": TOPIC_COLORS["qwen"],
}
SHADE = "#f1efe9"
LABEL_WIDTH = 0.035  # of the time axis, for an event number
LANE_HEIGHT = 22  # pixels
MAX_LINES = 8  # more lines in one chart are unreadable
HEAT = [[0, "#f3f7fc"], [0.5, "#7fb2ea"], [1, "#0d3f7a"]]


def _style(figure: go.Figure, height: int = 420) -> go.Figure:
    figure.update_layout(
        height=height,
        margin=dict(l=60, r=24, t=48, b=48),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(family="system-ui, Segoe UI, sans-serif", size=13, color=INK),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
        hoverlabel=dict(bgcolor=SURFACE, font_color=INK),
    )
    figure.update_xaxes(showgrid=False, linecolor=GRID, tickfont_color=MUTED)
    figure.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED)
    return figure


def _shade_shift(figure: go.Figure, index: pd.DatetimeIndex) -> None:
    """Shade the weeks in which Google Trends is less reliable."""
    start, end = max(analysis.SEARCH_SHIFT, index.min()), index.max()
    if start < end:
        figure.add_vrect(x0=start, x1=end, fillcolor=SHADE, line_width=0, layer="below",
                         annotation_text="search data shift", annotation_position="bottom left",
                         annotation_font=dict(size=10, color=MUTED))


def _lanes(dates: pd.Series, span: pd.Timedelta) -> list[int]:
    """Give each event a row for its number, so that close events do not overlap."""
    last, lanes = {}, []
    for date in dates:
        lane = 0
        while lane in last and date - last[lane] < span * LABEL_WIDTH:
            lane += 1
        last[lane] = date
        lanes.append(lane)
    return lanes


def _mark_events(figure: go.Figure, events: pd.DataFrame | None, panel_height: int) -> None:
    """Draw a numbered vertical line per event; the name appears on hover."""
    if events is None or events.empty:
        return
    top_panel = [trace for trace in figure.data if trace.yaxis in (None, "y")]
    dates = pd.DatetimeIndex([date for trace in figure.data for date in trace.x])
    lanes = _lanes(events["date"], dates.max() - dates.min())
    # Leave room above the highest value, so the numbers never cover a peak.
    highest = max((pd.Series(trace.y).max() for trace in top_panel), default=100)
    if pd.notna(highest):
        room = (LANE_HEIGHT * (max(lanes) + 1) + 6) / panel_height
        figure.layout.yaxis.range = [0, highest / (1 - room)]
    for (number, event), lane in zip(events.iterrows(), lanes):
        figure.add_vline(x=event["date"], line=dict(color=INK, width=1, dash="dot"), layer="below")
        figure.add_annotation(
            x=event["date"], y=1, yref="y domain", yanchor="top", yshift=-LANE_HEIGHT * lane,
            text=f"<b>{number}</b>", showarrow=False, bgcolor=SURFACE, bordercolor=MUTED,
            borderpad=2, font=dict(size=11, color=INK),
            hovertext=f"{event['date']:%d %b %Y}: {event['event']}")


def empty(message: str) -> go.Figure:
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, font=dict(size=15, color=MUTED))
    figure.update_xaxes(visible=False).update_yaxes(visible=False)
    return _style(figure)


def timeline(frame: pd.DataFrame, indexed: bool,
             events: pd.DataFrame | None = None) -> go.Figure:
    """Show media and search over time: on one index or in their own units."""
    if indexed:
        figure = go.Figure()
        data = analysis.to_index(frame)
        for name, (label, color) in SERIES.items():
            figure.add_scatter(x=data.index, y=data[name], name=label, mode="lines",
                               line=dict(color=color, width=2),
                               hovertemplate="%{y:.0f}<extra>" + label + "</extra>")
        figure.update_yaxes(title_text="Index (highest value = 100)", rangemode="tozero")
    else:
        titles = ("Articles per 1,000 German articles", "Google Trends index (0-100)")
        figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                               subplot_titles=titles)
        for row, (name, (label, color)) in enumerate(SERIES.items(), start=1):
            figure.add_scatter(x=frame.index, y=frame[name], name=label, mode="lines",
                               line=dict(color=color, width=2), row=row, col=1,
                               hovertemplate="%{y:.1f}<extra>" + label + "</extra>")
        figure.update_yaxes(rangemode="tozero")
    _shade_shift(figure, frame.index)
    _mark_events(figure, events, 320 if indexed else 195)
    figure.update_layout(hovermode="x unified")
    _style(figure, 420 if indexed else 540)
    if not indexed:
        figure.update_layout(showlegend=False)
    return figure


def scatter(frame: pd.DataFrame, as_changes: bool) -> go.Figure:
    """Plot search against media, one dot per period, with a fitted line."""
    pairs = frame.dropna()
    unit = "change" if as_changes else "level"
    figure = go.Figure()
    figure.add_scatter(
        x=pairs["media"], y=pairs["search"], mode="markers", showlegend=False,
        text=pairs.index.strftime("%d %b %Y"),
        marker=dict(size=9, color=MEDIA, opacity=0.75, line=dict(width=1, color=SURFACE)),
        hovertemplate="%{text}<br>media %{x:.1f}<br>search %{y:.1f}<extra></extra>",
    )
    if len(pairs) >= analysis.MIN_PERIODS and pairs["media"].nunique() > 1:
        fit = analysis.stats.linregress(pairs["media"], pairs["search"])
        ends = [pairs["media"].min(), pairs["media"].max()]
        figure.add_scatter(x=ends, y=[fit.intercept + fit.slope * x for x in ends], mode="lines",
                           line=dict(color=MUTED, width=2, dash="dash"), showlegend=False,
                           hoverinfo="skip")
    figure.update_xaxes(title_text=f"Media share, {unit} (articles per 1,000)")
    figure.update_yaxes(title_text=f"Search index, {unit}")
    return _style(figure)


def lag_bars(lags: pd.DataFrame, unit: str) -> go.Figure:
    """Show the correlation per time shift with the band of pure chance."""
    figure = go.Figure()
    figure.add_bar(x=lags["lag"], y=lags["correlation"], width=0.6, marker_color=MEDIA,
                   customdata=lags["n"], showlegend=False,
                   hovertemplate="lag %{x}<br>r = %{y:.2f}<br>n = %{customdata}<extra></extra>")
    for sign in (1, -1):
        figure.add_scatter(x=lags["lag"], y=sign * lags["band"], mode="lines",
                           line=dict(color=MUTED, width=1, dash="dot"), hoverinfo="skip",
                           name="approx. 95% range of chance", showlegend=sign == 1)
    figure.update_xaxes(title_text=f"← search first · shift in {unit} · media first →", dtick=1)
    figure.update_yaxes(title_text="Correlation", range=[-1, 1])
    return _style(figure)


def spikes(frame: pd.DataFrame, found: dict[str, pd.DataFrame],
           events: pd.DataFrame | None = None) -> go.Figure:
    """Mark the detected spikes in both series, one panel each."""
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                           subplot_titles=("Media: articles per 1,000",
                                           "Search: Google Trends index"))
    for row, (name, (label, color)) in enumerate(SERIES.items(), start=1):
        figure.add_scatter(x=frame.index, y=frame[name], mode="lines", name=label,
                           line=dict(color=color, width=2), row=row, col=1,
                           hovertemplate="%{y:.1f}<extra>" + label + "</extra>")
        figure.add_scatter(x=found[name].index, y=found[name]["value"], mode="markers",
                           marker=dict(size=11, color=INK, symbol="diamond"), row=row, col=1,
                           hovertemplate="%{y:.1f}<extra>spike</extra>")
    figure.update_yaxes(rangemode="tozero")
    _shade_shift(figure, frame.index)
    _mark_events(figure, events, 195)
    return _style(figure, 540).update_layout(showlegend=False)


def _panels(series: dict[str, pd.DataFrame]) -> list[str]:
    """Return which sides have data: both, or only searches."""
    return [name for name in SERIES if any(frame[name].notna().any() for frame in series.values())]


def topic_lines(series: dict[str, pd.DataFrame], labels: dict[str, str],
                events: pd.DataFrame | None = None) -> go.Figure:
    """Compare topics, each scaled to its own maximum: media above search."""
    panels = _panels(series)
    figure = make_subplots(rows=len(panels), cols=1, shared_xaxes=True, vertical_spacing=0.12,
                           subplot_titles=[f"{SERIES[name][0]} (topic maximum = 100)"
                                           for name in panels])
    used = []
    for topic, frame in series.items():
        data = analysis.to_index(frame)
        color = TOPIC_COLORS[topic]
        line = dict(color=color, width=2, dash=DASHES[used.count(color)])
        used.append(color)
        for row, name in enumerate(panels, start=1):
            # The legend entry sits in the last panel (search), which has every topic.
            figure.add_scatter(x=data.index, y=data[name], mode="lines", name=labels[topic],
                               legendgroup=topic, showlegend=row == len(panels),
                               line=line, row=row, col=1,
                               hovertemplate="%{y:.0f}<extra>" + labels[topic] + "</extra>")
    figure.update_yaxes(rangemode="tozero")
    _mark_events(figure, events, 210 if len(panels) == 2 else 300)
    figure.update_layout(hovermode="x unified")
    height = 600 if len(panels) == 2 else 440
    _style(figure, height).update_layout(legend_y=1.06 if len(panels) == 2 else 1.1, margin_t=76)
    return figure


def topic_heatmap(series: dict[str, pd.DataFrame], labels: dict[str, str],
                  events: pd.DataFrame | None = None) -> go.Figure:
    """Compare many topics: one row each, darker = closer to the topic's own maximum."""
    panels = _panels(series)
    data = {topic: analysis.to_index(frame) for topic, frame in series.items()}
    rows = {name: [topic for topic in data if data[topic][name].notna().any()] for name in panels}
    counts = [len(rows[name]) for name in panels]
    figure = make_subplots(rows=len(panels), cols=1, shared_xaxes=True, row_heights=counts,
                           vertical_spacing=48 / (26 * sum(counts) + 48),
                           subplot_titles=[f"{SERIES[name][0]} (topic maximum = 100)"
                                           for name in panels])
    for position, name in enumerate(panels, start=1):
        values = pd.DataFrame({labels[topic]: data[topic][name] for topic in rows[name]})
        figure.add_heatmap(
            x=values.index, y=list(values), z=values.T.to_numpy(), zmin=0, zmax=100, ygap=2,
            colorscale=HEAT, showscale=position == 1, colorbar=dict(title="Index", thickness=12),
            hovertemplate="%{y}<br>%{x|%d %b %Y}: %{z:.0f}<extra></extra>", row=position, col=1)
    below = 60
    if events is not None and not events.empty:
        dates = pd.DatetimeIndex([date for trace in figure.data for date in trace.x])
        lanes = _lanes(events["date"], dates.max() - dates.min())
        below += LANE_HEIGHT * (max(lanes) + 1)
        for (number, event), lane in zip(events.iterrows(), lanes):
            figure.add_vline(x=event["date"], line=dict(color=INK, width=1, dash="dot"))
            figure.add_annotation(
                x=event["date"], y=0, yref="paper", yanchor="top",
                yshift=-26 - LANE_HEIGHT * lane, text=f"<b>{number}</b>", showarrow=False,
                font=dict(size=11, color=INK),
                hovertext=f"{event['date']:%d %b %Y}: {event['event']}")
    _style(figure, 26 * sum(counts) + 48 * len(panels) + below)
    figure.update_yaxes(autorange="reversed", showgrid=False, tickfont_color=INK)
    return figure.update_layout(margin=dict(l=150, b=below, t=48))


def provider_lines(frame: pd.DataFrame, labels: dict[str, str],
                   events: pd.DataFrame | None = None) -> go.Figure:
    """Compare the searches for AI providers, all on the same scale."""
    figure = go.Figure()
    for provider in frame:
        figure.add_scatter(x=frame.index, y=frame[provider], mode="lines", name=labels[provider],
                           line=dict(color=PROVIDER_COLORS[provider], width=2),
                           hovertemplate="%{y:.0f}<extra>" + labels[provider] + "</extra>")
    figure.update_yaxes(title_text="Search index (highest ChatGPT week = 100)", rangemode="tozero")
    _shade_shift(figure, frame.index)
    _mark_events(figure, events, 320)
    return _style(figure).update_layout(hovermode="x unified")


def tone_line(tone: pd.Series) -> go.Figure:
    figure = go.Figure()
    figure.add_scatter(x=tone.index, y=tone, mode="lines", line=dict(color=MEDIA, width=2),
                       hovertemplate="%{x|%b %Y}: %{y:.2f}<extra></extra>")
    figure.add_hline(y=0, line=dict(color=MUTED, width=1))
    figure.update_yaxes(title_text="Average tone (below 0 = negative)")
    return _style(figure, 340)


def control_terms(trends: pd.DataFrame) -> go.Figure:
    """Show that the late-2025 shift also affects a term unrelated to AI."""
    terms = {"machine_learning": ("machine learning", TOPIC_COLORS["machine_learning"]),
             "control_project_management": ("project management (control)", "#f47230"),
             "control_recipe": ("rezept (control)", MUTED)}
    figure = go.Figure()
    for topic, (label, color) in terms.items():
        weeks = trends[trends["topic"] == topic]
        figure.add_scatter(x=weeks["week_start"], y=weeks["search_index"], mode="lines",
                           name=label, line=dict(color=color, width=2),
                           hovertemplate="%{y}<extra>" + label + "</extra>")
    figure.add_vline(x=analysis.SEARCH_SHIFT, line=dict(color=INK, width=1, dash="dot"))
    figure.update_yaxes(title_text="Google Trends index (0-100)", rangemode="tozero")
    return _style(figure, 340).update_layout(hovermode="x unified")
