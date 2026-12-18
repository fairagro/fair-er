import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from fairer import config
from fairer import rdi_insights
from fairer import rdi_scores
from fairer.rdi_scores import RDI_DATASETS, DIMENSIONS, get_rdi_scores, rdi_short_name
from fairer.names import FAIR_CHAMPION, SERVICES
from fairer.results_ui import full_table_height
from fairer.score_colors import SCORE_GREEN, SCORE_RED, SCORE_YELLOW, SERVICE_COLORS, score_color_hex

st.title("RDI Details")
st.markdown(
    "The FAIR scores of one research data infrastructure (RDI) in detail: per FAIR "
    "dimension, per individual metric, grouped by FAIR principle, and how the three "
    "evaluation services agree. For all RDIs side by side, see the RDI Overview."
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

with st.spinner("Computing the scores from the store – after data changes this can take a minute …"):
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

# The picker is bound to the URL (?rdi=BonaRes), so a view can be linked and
# shared; the RDI Overview links here the same way. Short names keep the URL
# readable; required=True keeps one RDI selected at all times.
short_to_name = {rdi_short_name(name): name for name in available}
st.segmented_control(
    "Research data infrastructure",
    list(short_to_name),
    default=next(iter(short_to_name)),
    required=True,
    key="rdi",
    bind="query-params",
)

dataset_name = short_to_name.get(st.session_state.get("rdi"), available[0])
info = scores_by_rdi[dataset_name]
dataset = RDI_DATASETS[dataset_name]

# The open tab is tracked (and kept in the URL, ?tab=Metrics); only its
# content is computed, the hidden tabs stay empty until they are opened.
tab_overview, tab_metrics, tab_principles, tab_agreement = st.tabs(
    ["Overview", "Metrics", "Principles", "Service Agreement"],
    key="tab",
    on_change="rerun",
    bind="query-params",
)

_score_color_hex = score_color_hex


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

if tab_overview.open:
    with tab_overview:
        dim_scores = info["dimension_scores"]
        # Overall as on the other pages, then the dimensions in F-A-I-R order.
        scores = {"Overall": info["overall"], **{d: dim_scores[d] for d in DIMENSIONS}}
        df = pd.DataFrame({"Dimension": list(scores.keys()), "Score": list(scores.values())})

        st.subheader(f"{dataset_name} - Scores Chart")
        st.caption(
            f"Average score of all {info['dataset_count']:,} publications in this dataset – "
            "overall and per FAIR dimension (0–1)."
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
        st.plotly_chart(fig, width="stretch")

        st.subheader(f"{dataset_name} - Scores Table")
        st.dataframe(
            df,
            hide_index=True,
            width="content",
            column_config={"Score": st.column_config.NumberColumn("Score", format="%.2f")},
        )
        st.caption(
            "Overall: per publication the mean of its service scores (each service counts "
            "equally), averaged over all publications. Dimensions: average of all tests "
            "in that dimension."
        )

        caption = (
            f"{info['dataset_count']:,} publications · "
            f"{info['measurement_count']:,} measurements · "
            f"as of {str(info['computed_at']).replace('T', ' ')[:16]}"
        )
        if not config.demo:
            # Store details only matter to the person maintaining the triplestore.
            source = "previously computed" if info["status"] == "cache" else "just computed"
            caption += f" · {info['triples']:,} triples · {source}"
        st.caption(caption)

        # How many publications each service actually returned results for
        # (time-outs leave gaps), and how many are not datasets.
        coverage = info.get("service_coverage")
        if coverage:
            total = info["dataset_count"]
            parts = " · ".join(f"{name} {n:,}" for name, n in coverage.items())
            coverage_text = f"Publications with results: {parts} (of {total:,})."
            non_datasets = info.get("non_dataset_count", 0)
            if non_datasets:
                one = non_datasets == 1
                coverage_text += (
                    f" {non_datasets:,} of them {'is' if one else 'are'} registered as a publication "
                    f"(e.g. an article), not a dataset; {FAIR_CHAMPION} results for "
                    f"{'it' if one else 'those'} are not counted, because its tests are designed "
                    "for datasets."
                )
            if any(n < total for n in coverage.values()):
                coverage_text += (
                    " A service without a result for a publication gave none in the evaluation "
                    "run (e.g. a time-out or an unreachable landing page)."
                )
            st.caption(coverage_text)

        # Straight to the list of this RDI's publications, filtered.
        st.page_link(
            "app_pages/browse_publications.py",
            label=f"Browse the {info['dataset_count']:,} publications of {rdi_short_name(dataset_name)}",
            icon=":material/table_rows:",
            query_params={"rdis": rdi_short_name(dataset_name)},
        )

if tab_metrics.open:
    metric_rows = rdi_insights.metric_table(dataset, force=force)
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
            st.plotly_chart(fig, width="stretch")

        st.caption(
            "An avg. score of 0.000 means no publication of this RDI passed the test – the service "
            "scored every publication 0. Many sub-tests (especially F-UJI) are binary (0/1), so "
            "0.000 rows are normal; the 'Min. avg. score' slider filters them out. "
            "Pass rate = share of publications with a score ≥ 0.5."
        )
        table = (
            view[["service", "label", "dimension", "mean", "doi_count", "pass_rate"]]
            .assign(
                mean=view["mean"].round(3),
                pass_rate=(view["pass_rate"] * 100).round(0).astype(int).astype(str) + " %",
            )
            .reset_index(drop=True)
        )
        with st.expander(f"Show all {len(table)} tests as a table"):
            st.dataframe(
                _styled_score_table(table),
                width="stretch",
                height=full_table_height(len(table)),
            )

if tab_principles.open:
    principle_rows = rdi_insights.principle_table(dataset, force=force)
    with tab_principles:
        st.subheader("Grouped by FAIR principle")
        st.caption(
            "Multiple metrics – also from different services – test the same principle "
            "(e.g. licenses: R1.1). '–' = the principle is not tested by this service."
        )
        fig = go.Figure()
        for service in SERVICES:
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
        st.plotly_chart(fig, width="stretch")

        mean_cols = [f"mean_{s}" for s in SERVICES]
        display = principle_rows[["principle", "name", *mean_cols, "doi_count"]].copy()
        for col in mean_cols:
            display[col] = display[col].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
        display = display.rename(columns={
            "principle": "Principle", "name": "Name", "doi_count": "Publications",
            **{f"mean_{s}": s for s in SERVICES},
        })
        st.table(display.reset_index(drop=True))

if tab_agreement.open:
    agreement_rows = rdi_insights.service_agreement(dataset, force=force)
    with tab_agreement:
        st.subheader("Service agreement")
        st.caption(
            "Spread = average of the maximum deviation between the services per publication. "
            "Exact = share of publications where all present services score identically. "
            "Correlation = mean Spearman correlation per publication."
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
        st.plotly_chart(fig, width="stretch")

        mean_cols = [f"mean_{s}" for s in SERVICES]
        display = agreement_rows[
            ["principle", "name", *mean_cols, "spread", "exact_agreement", "correlation"]
        ].copy()
        for col in [*mean_cols, "spread", "exact_agreement", "correlation"]:
            display[col] = display[col].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")
        display = display.rename(columns={
            "principle": "Principle", "name": "Name", "spread": "Spread",
            "exact_agreement": "Exact", "correlation": "Correlation",
            **{f"mean_{s}": s for s in SERVICES},
        })
        st.table(display.reset_index(drop=True))
