from pathlib import Path

import dash
from dash import Dash, Input, Output, State, dcc, html, dash_table
import plotly.graph_objects as go
import pandas as pd

from src.analysis_utils import (
    compare_channels,
    generate_synthetic_lightcurve,
    load_csv_from_upload,
    phase_fold,
    recommend_bin_range,
    summarize_binned_curve,
)


DATA_PATH = Path("data/sample_lightcurve.csv")
DEFAULT_PERIOD = 7.0 / 60.0 / 24.0
CANDIDATE_BINS = list(range(30, 261, 10))


if DATA_PATH.exists():
    BASE_DF = pd.read_csv(DATA_PATH)
else:
    BASE_DF = generate_synthetic_lightcurve()


def make_upload_notice(filename: str | None) -> str:
    return f"Using uploaded file: {filename}" if filename else "Using included sample astronomical light curve"


def create_phase_plot(df: pd.DataFrame, period: float, bin_count: int, channel: str) -> go.Figure:
    if channel != "all":
        df = df[df["channel"] == channel].copy()

    folded = phase_fold(df, period)
    binned = summarize_binned_curve(folded, bin_count)
    occupied = binned[binned["occupied"]]

    fig = go.Figure()
    fig.add_trace(
        go.Scattergl(
            x=folded["phase"],
            y=folded["flux"],
            mode="markers",
            marker=dict(size=4, opacity=0.25),
            name="Raw folded points",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=occupied["phase_center"],
            y=occupied["mean_flux"],
            mode="lines+markers",
            line=dict(width=3),
            name="Binned mean",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=list(occupied["phase_center"]) + list(occupied["phase_center"])[::-1],
            y=list(occupied["mean_flux"] + occupied["stderr"]) + list((occupied["mean_flux"] - occupied["stderr"])[::-1]),
            fill="toself",
            fillcolor="rgba(30, 136, 229, 0.15)",
            line=dict(color="rgba(255,255,255,0)"),
            hoverinfo="skip",
            name="Uncertainty band",
        )
    )
    fig.update_layout(
        title="Folded light curve with uncertainty-aware binning",
        xaxis_title="Phase",
        yaxis_title="Normalized flux",
        template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=30, r=20, t=60, b=30),
    )
    return fig


def create_bin_score_plot(df: pd.DataFrame, period: float, channel: str) -> tuple[go.Figure, tuple[int, int], int]:
    if channel != "all":
        df = df[df["channel"] == channel].copy()
    folded = phase_fold(df, period)
    table, recommended_range, best_bin = recommend_bin_range(folded, CANDIDATE_BINS)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=table["bin_count"],
            y=table["score"],
            mode="lines+markers",
            name="Quality score",
        )
    )
    fig.add_vrect(
        x0=recommended_range[0],
        x1=recommended_range[1],
        fillcolor="rgba(76,175,80,0.15)",
        line_width=0,
        annotation_text="Recommended range",
        annotation_position="top left",
    )
    fig.add_vline(x=best_bin, line_dash="dash", annotation_text=f"Best: {best_bin}")
    fig.update_layout(
        title="Automatic phase-bin recommendation",
        xaxis_title="Number of phase bins",
        yaxis_title="Composite quality score",
        template="plotly_white",
        margin=dict(l=30, r=20, t=60, b=30),
    )
    return fig, recommended_range, best_bin


def create_channel_comparison_table(df: pd.DataFrame, period: float, bin_count: int):
    table = compare_channels(df, period, bin_count)
    table["mean_uncertainty"] = table["mean_uncertainty"].round(5)
    table["flux_range"] = table["flux_range"].round(5)
    return table.to_dict("records")


app: Dash = dash.Dash(__name__, title="AstroPhase Studio")
server = app.server

app.layout = html.Div(
    [
        html.H1("AstroPhase Studio", className="title"),
        html.P(
            "Interactive and uncertainty-aware phase-binning explorer for astronomical time-series analysis.",
            className="subtitle",
        ),
        html.Div(
            [
                html.Div(
                    [
                        html.H3("Controls"),
                        dcc.Upload(
                            id="upload-data",
                            children=html.Div(["Drag and drop or ", html.A("select a CSV file")]),
                            className="upload-box",
                            multiple=False,
                        ),
                        html.Div(id="upload-status", className="upload-status"),
                        html.Label("Orbital period"),
                        dcc.Input(id="period-input", type="number", value=DEFAULT_PERIOD, step=0.00001),
                        html.Label("Phase bins"),
                        dcc.Slider(id="bin-slider", min=30, max=260, step=10, value=150,
                                   marks={30: "30", 100: "100", 150: "150", 200: "200", 260: "260"}),
                        html.Label("Channel"),
                        dcc.Dropdown(id="channel-dropdown", options=[], value="all", clearable=False),
                        html.Div(id="recommendation-box", className="recommendation-box"),
                    ],
                    className="sidebar",
                ),
                html.Div(
                    [
                        dcc.Graph(id="phase-plot"),
                        dcc.Graph(id="score-plot"),
                        html.H3("Channel comparison"),
                        dash_table.DataTable(
                            id="comparison-table",
                            style_table={"overflowX": "auto"},
                            style_cell={"padding": "8px", "textAlign": "left"},
                            style_header={"fontWeight": "bold"},
                        ),
                    ],
                    className="main-panel",
                ),
            ],
            className="layout-grid",
        ),
        dcc.Store(id="stored-data"),
    ],
    className="page",
)


@app.callback(
    Output("stored-data", "data"),
    Output("upload-status", "children"),
    Output("channel-dropdown", "options"),
    Output("channel-dropdown", "value"),
    Input("upload-data", "contents"),
    State("upload-data", "filename"),
)
def handle_upload(contents, filename):
    if contents:
        df = load_csv_from_upload(contents, filename)
        notice = make_upload_notice(filename)
    else:
        df = BASE_DF.copy()
        notice = make_upload_notice(None)

    channels = sorted(df["channel"].dropna().astype(str).unique().tolist())
    options = [{"label": "All channels", "value": "all"}] + [
        {"label": ch.replace("_", " ").title(), "value": ch} for ch in channels
    ]
    return df.to_json(date_format="iso", orient="split"), notice, options, "all"


@app.callback(
    Output("phase-plot", "figure"),
    Output("score-plot", "figure"),
    Output("recommendation-box", "children"),
    Output("comparison-table", "data"),
    Output("comparison-table", "columns"),
    Input("stored-data", "data"),
    Input("period-input", "value"),
    Input("bin-slider", "value"),
    Input("channel-dropdown", "value"),
)
def update_dashboard(stored_data, period, bin_count, channel):
    df = pd.read_json(stored_data, orient="split") if stored_data else BASE_DF.copy()
    period = float(period) if period and period > 0 else DEFAULT_PERIOD

    phase_fig = create_phase_plot(df, period, int(bin_count), channel)
    score_fig, recommended_range, best_bin = create_bin_score_plot(df, period, channel)

    recommendation = html.Div(
        [
            html.H4("Automatic suggestion"),
            html.P(f"Best phase-bin count: {best_bin}"),
            html.P(f"Recommended range: {recommended_range[0]} to {recommended_range[1]} bins"),
            html.P("This range balances within-bin uncertainty, curve smoothness, and bin coverage."),
        ]
    )

    records = create_channel_comparison_table(df, period, int(bin_count))
    columns = [{"name": c.replace("_", " ").title(), "id": c} for c in records[0].keys()] if records else []
    return phase_fig, score_fig, recommendation, records, columns


if __name__ == "__main__":
    app.run(debug=False)
