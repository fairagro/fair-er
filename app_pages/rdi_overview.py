"""Landing page: how FAIR are the FAIRagro research data infrastructures?

One look at all RDIs with data in the triplestore – a heatmap per FAIR
dimension and an overall ranking. Each RDI links to its detail page.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fairer.rdi_scores import DIMENSIONS, get_rdi_scores, rdi_short_name
from fairer.score_colors import SCORE_GREEN, SCORE_RED, SCORE_YELLOW, score_color_hex

st.title("RDI Overview")
st.markdown(
    "How FAIR are the research data infrastructures (RDIs) of the FAIRagro "
    "consortium? Every publication of an RDI is assessed by three independent "
    "evaluation services; the scores below are the averages over all assessed "
    "publications, from 0 (no test passed) to 1 (all tests passed)."
)

with st.spinner("Computing the scores from the store – after data changes this can take a minute …"):
    scores_by_rdi = get_rdi_scores()
rows = []
for rdi, info in scores_by_rdi.items():
    if info["status"] == "no_data":
        continue
    rows.append(
        {
            "RDI": rdi,
            "Publications": info.get("dataset_count", 0),
            "Overall": info["overall"],
            **{d: info["dimension_scores"][d] for d in DIMENSIONS},
        }
    )

if not rows:
    st.info("No RDI data in the triplestore yet.")
    st.stop()

compare = pd.DataFrame(rows).set_index("RDI").sort_values("Overall", ascending=False)

# --- Key figures -----------------------------------------------------------
figures = st.grid(3)
figures.metric("RDIs assessed", len(compare), border=True)
figures.metric("Publications assessed", f"{int(compare['Publications'].sum()):,}", border=True)
figures.metric(
    "Highest overall score",
    f"{compare['Overall'].iloc[0]:.2f} · {rdi_short_name(compare.index[0])}",
    help=compare.index[0],
    border=True,
)


def _open_details(rdi: str) -> None:
    """Open RDI Details for one RDI (its short name goes into the URL)."""
    st.switch_page("app_pages/rdi_evaluation.py", query_params={"rdi": rdi_short_name(rdi)})


def _clicked_rdi(event) -> str | None:
    """The RDI of a clicked chart element (its y value), if any."""
    points = event.selection.points if event and event.selection else []
    rdi = points[0].get("y") if points else None
    return rdi if rdi in compare.index else None

# --- Heatmap: RDI x FAIR dimension ----------------------------------------
st.subheader("Scores per FAIR dimension")
st.caption("Average score per RDI and FAIR dimension; hover for details, click a cell to open the RDI.")
heat = compare[["Overall", *DIMENSIONS]]
fig = go.Figure(
    go.Heatmap(
        z=heat.values,
        x=list(heat.columns),
        y=heat.index,
        colorscale=[[0, SCORE_RED], [0.5, SCORE_YELLOW], [1, SCORE_GREEN]],
        zmin=0,
        zmax=1,
        text=heat.round(2).values.astype(str),
        texttemplate="%{text}",
        hovertemplate="<b>%{y}</b><br>%{x}: %{z:.2f}<extra></extra>",
    )
)
fig.update_layout(
    height=max(220, 60 * len(heat) + 120),
    yaxis={"title": None, "autorange": "reversed"},  # best RDI on top
)
_event = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode="points", key="overview_heatmap")
if _clicked_rdi(_event):
    _open_details(_clicked_rdi(_event))

# --- Ranking ----------------------------------------------------------------
st.subheader("Overall ranking")
st.caption(
    "Per publication the mean of its three service scores (each service counts "
    "equally, however many tests it runs), averaged over all publications of the RDI "
    "– the same overall score as for a single evaluation. Click a bar to open the RDI."
)
ranking = compare["Overall"].sort_values(ascending=True)  # bars: best at the top
fig = go.Figure(
    go.Bar(
        x=ranking.values,
        y=ranking.index,
        orientation="h",
        marker={"color": [score_color_hex(v) for v in ranking.values]},
        text=ranking.round(2).astype(str),
        textposition="outside",
    )
)
fig.update_layout(
    xaxis_title="Overall score (0–1)",
    yaxis_title=None,
    xaxis={"range": [0, 1.1]},
    height=max(220, 50 * len(ranking) + 120),
    showlegend=False,
)
_event = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode="points", key="overview_ranking")
if _clicked_rdi(_event):
    _open_details(_clicked_rdi(_event))

# --- Jump to the details of one RDI ----------------------------------------
st.subheader("RDI details")
st.caption("Open the detailed view of an RDI: individual metrics, FAIR principles and service agreement.")


# Real links (with the RDI in the URL), so they can also be opened in a new tab.
links = st.grid("auto", min_column_width=220)
for rdi in compare.index:
    n = int(compare.loc[rdi, "Publications"])
    links.page_link(
        "app_pages/rdi_evaluation.py",
        label=f"{rdi_short_name(rdi)}  ·  {n:,} publications",
        help=rdi,
        query_params={"rdi": rdi_short_name(rdi)},
        width="stretch",
    )
