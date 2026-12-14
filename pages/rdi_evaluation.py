import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from fairer import config
from fairer import rdi_insights
from fairer import rdi_scores
from fairer.rdi_scores import RDI_DATASETS, DIMENSIONS, get_rdi_scores

st.title("RDI Evaluation")
st.markdown(
    "Average FAIR scores of the research data infrastructures (RDIs) stored in the "
    "triplestore. Pick a dataset to see its scores per FAIR dimension, the individual "
    "metrics, the FAIR-principle grouping, and how the three evaluation services agree."
)

# Maintenance tool for the person who manages the triplestore: it skips the
# stored scores and recomputes them. Hidden in the public demo, because
# visitors cannot add data to the store – and scores already recalculate
# automatically whenever a dataset's triple count changes.
if not config.demo:
    if st.button(
        "Recompute scores from the triplestore",
        help="Recomputes all scores directly from the triplestore, skipping the "
             "stored results. Only needed after data changes that leave the "
             "triple counts untouched (scores normally recalculate "
             "automatically when a triple count changes).",
    ):
        st.session_state["rdi_force"] = True
force = st.session_state.pop("rdi_force", False)
if force:
    rdi_scores.clear_cache()
    rdi_insights.clear_cache()

scores_by_rdi = get_rdi_scores(force=force)

# Only RDIs that actually have data in the triplestore are selectable,
# in alphanumerical (case-insensitive alphabetical) order.
available = sorted(
    (name for name, info in scores_by_rdi.items() if info["status"] != "no_data"),
    key=str.lower,
)
if not available:
    st.info("No data in the triplestore for the configured RDI datasets yet.")
    st.stop()

# The selection lives in session state and is updated via on_click, so the
# check mark is up to date right after a click (same pattern as the
# SPARQL Explorer dataset picker).
st.session_state.setdefault("rdi_selected", available[0])
if st.session_state["rdi_selected"] not in available:
    st.session_state["rdi_selected"] = available[0]

def _select_rdi(label: str) -> None:
    st.session_state["rdi_selected"] = label

# Selected chips render as primary buttons (FAIRagro green); dark text
# keeps them readable.
st.markdown(
    """<style>
div[data-testid="stButton"] button[kind="primary"] {
  color: #111 !important;
}
</style>""",
    unsafe_allow_html=True,
)

st.caption("RDI dataset:")
st.caption(
    "Choose which research data infrastructure to analyse; each one is "
    "stored as a single named graph in the triplestore."
)
with st.container(border=True):
    for name in available:
        active = st.session_state["rdi_selected"] == name
        st.button(
            ("✓ " if active else "") + name,
            key=f"rdi_chip_{name}",
            type="primary" if active else "secondary",
            on_click=_select_rdi,
            args=(name,),
            use_container_width=True,
        )

dataset_name = st.session_state["rdi_selected"]
info = scores_by_rdi[dataset_name]
dataset = RDI_DATASETS[dataset_name]
metric_rows = rdi_insights.metric_table(dataset, force=force)
principle_rows = rdi_insights.principle_table(dataset, force=force)
agreement_rows = rdi_insights.service_agreement(dataset, force=force)

tab_overview, tab_metrics, tab_principles, tab_agreement, tab_compare = st.tabs(
    ["Overview", "Metrics", "Principles", "Service Agreement", "RDI Comparison"]
)

# App-wide color concept: score values use traffic-light colors (FAIRagro
# green = 1.0 / pass, yellow = partial, red = 0.0 / fail); services get
# distinct colors that are not traffic-light colors; dimensions are
# deliberately uncolored (neutral gray structure).
SCORE_GREEN = "#6ABF5C"
SCORE_YELLOW = "#f5d547"
SCORE_RED = "#e45756"
# Blue and purple read too alike at small sizes, so Champion is brown.
SERVICE_COLORS = {"FAIR-Checker": "#4c78a8", "Champion": "#9c6612", "FUJI": "#17becf"}


def _score_color_hex(value: float) -> str:
    """Traffic-light color for a 0-1 score: green = pass, red = fail."""
    v = 0.0 if pd.isna(value) else min(max(float(value), 0.0), 1.0)
    if v >= 0.999:
        return SCORE_GREEN
    if v <= 0.001:
        return SCORE_RED
    return SCORE_YELLOW


def _score_color(value: float) -> str:
    """Cell background for a 0-1 score: red -> yellow -> green (no matplotlib needed)."""
    if pd.isna(value):
        return ""
    t = min(max(float(value), 0.0), 1.0)
    red, yellow, green = (228, 87, 86), (245, 213, 71), (106, 191, 92)
    if t <= 0.5:
        a, b, w = red, yellow, t / 0.5
    else:
        a, b, w = yellow, green, (t - 0.5) / 0.5
    r, g, bl = (int(round((1 - w) * x + w * y)) for x, y in zip(a, b))
    return f"background-color: rgb({r},{g},{bl});"


def _styled_score_table(table: pd.DataFrame):
    """The metrics table with the score column colored red (0) to green (1)."""
    return table.style.map(_score_color, subset=["mean"])

with tab_overview:
    dim_scores = info["dimension_scores"]
    scores = {
        "All Tests Average": info["all_tests_average"],
        **dim_scores,
        "FAIR Dimensions Average": sum(dim_scores[d] for d in dim_scores) / 4,
    }
    df = pd.DataFrame({"Dimension": list(scores.keys()), "Score": list(scores.values())})

    st.subheader(f"{dataset_name} - Scores Chart")
    st.caption(
        "Average score of all publications in this dataset – overall and per FAIR "
        "dimension (0–1)."
    )
    fig = go.Figure(
        go.Bar(
            x=df["Dimension"],
            y=df["Score"],
            marker={"color": [_score_color_hex(s) for s in df["Score"]]},
            text=[f"{s:.2f}" for s in df["Score"]],
            textposition="outside",
        )
    )
    fig.update_layout(
        xaxis_title="Dimension",
        yaxis_title="Score",
        yaxis={"range": [0, 1]},
        showlegend=False,
        height=400,
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader(f"{dataset_name} - Scores Table")
    st.table(df)

    source = "previously computed" if info["status"] == "cache" else "just computed"

    st.caption(
        f"{info['measurement_count']:,} measurements over "
        f"{info['triples']:,} triples · {source} · as of {info['computed_at']}"
    )

with tab_metrics:
    st.subheader("Metrics in detail")
    col1, col2, col3 = st.columns(3)
    dims = sorted(metric_rows["dimension"].dropna().unique())
    # The service filter always offers the services FAIR-ER runs today, plus
    # any service that actually occurs in the stored data (e.g. legacy rows).
    services = sorted(set(rdi_insights.SERVICE_NAMES.values())
                      | set(metric_rows["service"].unique()))
    dim_sel = col1.multiselect("Dimension", dims, default=dims)
    svc_sel = col2.multiselect("Service", services, default=services)
    min_score = col3.slider("Min. avg. score", 0.0, 1.0, 0.0, 0.05)
    search = st.text_input("Search (metric name)", "")

    view = metric_rows[
        metric_rows["dimension"].isin(dim_sel)
        & metric_rows["service"].isin(svc_sel)
        & (metric_rows["mean"] >= min_score)
    ]
    if search:
        view = view[view["label"].str.contains(search, case=False, na=False)]
    view = view.sort_values("mean")

    st.caption(f"{len(view)} of {len(metric_rows)} metrics · worst first")

    # Dot plot of ALL filtered metrics (not just the worst ones): the shape of
    # the distribution stays visible, so zero-scoring metrics are readable in
    # context. The chart follows the filters above, like the table below.
    n = len(view)
    if n:
        chart_view = view.iloc[::-1]  # plotly starts at the bottom; keep worst on top
        hover = (
            "<b>%{y}</b><br>Avg. score: %{x:.3f}<br>"
            "%{customdata[0]} · %{customdata[1]} DOIs · Pass rate: %{customdata[2]:.0%}"
        )
        fig = go.Figure()
        for dim, sub in chart_view.groupby(chart_view["dimension"].fillna("Unknown"), sort=False):
            fig.add_trace(
                go.Scatter(
                    x=sub["mean"],
                    y=sub["label"].astype(str) + " (" + sub["service"].astype(str) + ")",
                    mode="markers",
                    name=str(dim).capitalize(),
                    marker={"size": 9, "color": [_score_color_hex(v) for v in sub["mean"]]},
                    customdata=[
                        sub["service"].astype(str).tolist(),
                        sub["doi_count"].astype(int).tolist(),
                        sub["pass_rate"].tolist(),
                    ],
                    hovertemplate=hover,
                    showlegend=False,
                )
            )
        # Legend keys for the traffic-light score colors (dots carry them
        # per point, so no data trace can serve as a legend entry).
        for label, color in (
            ("Score 1.0", SCORE_GREEN),
            ("Partial", SCORE_YELLOW),
            ("Score 0.0", SCORE_RED),
        ):
            fig.add_trace(
                go.Scatter(
                    x=[None], y=[None], mode="markers",
                    marker={"size": 9, "color": color},
                    name=label, hoverinfo="skip",
                )
            )
        fig.add_vline(x=0.5, line=dict(color="gray", width=1, dash="dot"))
        fig.update_layout(
            xaxis_title="Avg. score",
            yaxis_title=None,
            xaxis={"range": [0, 1.02]},
            height=max(420, 22 * n + 120),
            legend={"orientation": "h", "yanchor": "bottom", "y": 1.03},
            margin={"t": 50},
        )
        st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "An avg. score of 0.000 means no dataset of this RDI passed the test – the service "
        "scored every dataset 0. Many sub-tests (especially FUJI) are binary (0/1), so "
        "0.000 rows are normal; the 'Min. avg. score' slider filters them out. "
        "Pass rate = share of datasets with a score ≥ 0.5."
    )
    table = (
        view[["service", "label", "dimension", "mean", "doi_count", "pass_rate"]]
        .assign(
            mean=view["mean"].round(3),
            pass_rate=(view["pass_rate"] * 100).round(0).astype(int).astype(str) + " %",
        )
        .reset_index(drop=True)
    )
    st.dataframe(_styled_score_table(table), use_container_width=True)

with tab_principles:
    st.subheader("Grouped by FAIR principle")
    st.caption(
        "Multiple metrics – also from different services – test the same principle "
        "(e.g. licenses: R1.1). '–' = the principle is not tested by this service."
    )
    fig = go.Figure()
    for service in ["FAIR-Checker", "Champion", "FUJI"]:
        values = principle_rows[f"mean_{service}"]
        fig.add_trace(
            go.Bar(
                x=values,
                y=principle_rows["name"],
                name=service,
                orientation="h",
                marker={"color": SERVICE_COLORS[service]},
            )
        )
    fig.update_layout(
        barmode="group",
        xaxis_title="Avg. score",
        yaxis_title=None,
        xaxis={"range": [0, 1]},
        height=760,
    )
    st.plotly_chart(fig, use_container_width=True)

    display = principle_rows[
        ["principle", "name", "mean_FAIR-Checker", "mean_Champion", "mean_FUJI", "doi_count"]
    ].copy()
    for col in ["mean_FAIR-Checker", "mean_Champion", "mean_FUJI"]:
        display[col] = display[col].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
    st.table(display.reset_index(drop=True))

with tab_agreement:
    st.subheader("Service agreement")
    st.caption(
        "Spread = average of the maximum deviation between the services per dataset. "
        "Exact = share of datasets where all present services score identically. "
        "Correlation = mean Spearman correlation per dataset."
    )
    fig = go.Figure(
        go.Bar(
            x=agreement_rows["spread"],
            y=agreement_rows["name"],
            orientation="h",
            marker={"color": "#555867"},
            text=[
                f"{s:.2f} · {int(a * 100)} % exact" if pd.notna(a) else f"{s:.2f}"
                for s, a in zip(agreement_rows["spread"], agreement_rows["exact_agreement"])
            ],
            textposition="outside",
        )
    )
    fig.update_layout(
        xaxis_title="Spread (highest first)",
        yaxis_title=None,
        height=700,
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)

    display = agreement_rows[
        ["principle", "name", "mean_FAIR-Checker", "mean_Champion", "mean_FUJI", "spread", "exact_agreement", "correlation"]
    ].copy()
    for col in ["mean_FAIR-Checker", "mean_Champion", "mean_FUJI", "spread", "exact_agreement", "correlation"]:
        display[col] = display[col].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
    st.table(display.reset_index(drop=True))

with tab_compare:
    st.subheader("All RDIs compared")
    st.caption(
        "Average scores of all datasets with data – a heatmap per FAIR dimension and "
        "an overall ranking."
    )
    rows = []
    for rdi, rinfo in scores_by_rdi.items():
        if rinfo["status"] == "no_data":
            continue
        rows.append(
            {
                "RDI": rdi,
                "Overall": rinfo["all_tests_average"],
                **{d.capitalize(): rinfo["dimension_scores"][d] for d in DIMENSIONS},
            }
        )
    compare = pd.DataFrame(rows).set_index("RDI")
    if compare.empty:
        st.info("No data available yet.")
    else:
        fig = go.Figure(
            go.Heatmap(
                z=compare.values,
                x=list(compare.columns),
                y=compare.index,
                colorscale=[[0, SCORE_RED], [0.5, SCORE_YELLOW], [1, SCORE_GREEN]],
                zmin=0,
                zmax=1,
                text=compare.round(2).values.astype(str),
                texttemplate="%{text}",
                hovertemplate="<b>%{y}</b><br>%{x}: %{z:.2f}<extra></extra>",
            )
        )
        fig.update_layout(height=max(220, 60 * len(compare) + 120), yaxis_title=None)
        st.plotly_chart(fig, use_container_width=True)

        ranking = compare["Overall"].sort_values(ascending=False)
        fig = go.Figure(
            go.Bar(
                x=ranking.values,
                y=ranking.index,
                orientation="h",
                marker={"color": [_score_color_hex(v) for v in ranking.values]},
                text=ranking.round(2).astype(str),
                textposition="outside",
            )
        )
        fig.update_layout(
            xaxis_title="Overall (all tests)",
            yaxis_title=None,
            xaxis={"range": [0, 1.1]},
            height=max(220, 50 * len(ranking) + 120),
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)
