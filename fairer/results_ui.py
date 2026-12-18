"""Streamlit rendering of FAIR assessment results: summary cards, chart, filterable checks table, priorities."""

from statistics import mean

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER
from fairer.overview_builder import TOOL_ORDER
from fairer.score_colors import SERVICE_COLORS
from fairer.recommendations import PRINCIPLE_ORDER

DIMENSIONS = ["Findability", "Accessibility", "Interoperability", "Reusability"]
STATUS_ORDER = {"fail": 0, "partial": 1, "pass": 2}
STATUS_ICON = {"pass": "✅", "partial": "🟡", "fail": "❌"}
TOOL_LABEL = {"Champion": FAIR_CHAMPION, "F-UJI": F_UJI, "FC": FAIR_CHECKER}
LEVEL_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}
# Service colors: distinct hues that are not traffic-light colors (score
# values are always shown as red/yellow/green elsewhere in the app); blue
# and purple read too alike at small sizes, so Champion is brown.
_CHART_COLORS = SERVICE_COLORS


GRAPH_CAPTION = (
    "One row per FAIR dimension, one dot per measured metric — green: pass (1.0), "
    "yellow: partial, red: fail (0.0) — with a tick to the service that measured it "
    "(blue: FAIR-Checker, brown: FAIR Champion, teal: F-UJI). Hover for details; "
    "drag to pan, double-click to reset."
)


def render_results(overview: dict, scores: dict, doi: str,
                   title: str | None = None, graph_fig: go.Figure | None = None) -> None:
    """Result view: header, score cards, charts, priorities, all checks.

    graph_fig is the per-metric graph (built by the page from the RDF); when
    given it is the default chart, with the per-dimension bars as second tab.
    """
    st.markdown(f"### {title}" if title else f"### Result for `{doi}`")
    meta = [f"DOI: [{doi}](https://doi.org/{doi})"]
    if overview.get("object_type"):
        meta.append(f"registered as: {overview['object_type']}")
    st.caption(" · ".join(meta))

    _summary_cards(overview)

    if graph_fig is not None:
        tab_metric, tab_dimension = st.tabs(["Per metric", "Per dimension"])
        with tab_metric:
            st.caption(GRAPH_CAPTION)
            event = st.plotly_chart(
                graph_fig,
                width="stretch",
                # No scroll zoom: in the middle of the page the mouse wheel
                # must scroll the page, not zoom the graph.
                config={"displayModeBar": False, "scrollZoom": False},
                # A click on a metric dot shows that test below the graph.
                on_select="rerun",
                selection_mode="points",
                key=f"metric_graph_{doi}",
            )
            _clicked_metric(event)
        with tab_dimension:
            st.plotly_chart(_dimension_chart(scores), width="stretch")
    else:
        st.plotly_chart(_dimension_chart(scores), width="stretch")

    _priorities(overview["priorities"])

    entries = [e for tool_entries in overview["details"].values() for e in tool_entries]
    if entries:
        with st.expander(f"Show all {len(entries)} checks as a table"):
            _checks_table(entries)
    if overview["unmapped"]:
        with st.expander(f"{len(overview['unmapped'])} metrics without an explanation"):
            st.code(", ".join(overview["unmapped"]))


def _clicked_metric(event) -> None:
    """Details of the metric dot clicked in the per-metric graph."""
    points = event.selection.points if event and event.selection else []
    data = next((p.get("customdata") for p in points if p.get("customdata")), None)
    if not data:
        st.caption("Click a metric dot to see its test here.")
        return
    label, service, value, definition = data
    with st.container(border=True):
        st.markdown(f"**{label}** · measured by {service} · result **{float(value):.2f}**")
        if definition:
            st.caption(definition)


def _summary_cards(overview: dict) -> None:
    tools = overview["tools"]
    if not tools:
        st.info("No evaluations available.")
        return
    # One scale app-wide: scores are 0-1 averages (as on the RDI pages); the
    # test counts below each score are counts, never percentages, so the two
    # cannot be mistaken for each other (a partial result adds 0.5 to the
    # score but does not count as passed).
    present = [t for t in TOOL_ORDER if t in tools]
    st.caption(
        "Score = average test result from 0 (failed) to 1 (passed). "
        "Below each score: ✅ passed · 🟡 partly met (counts as 0.5) · ❌ failed tests. "
        "F-UJI checks a metric with several sub-tests; they are averaged into one test per metric."
    )
    # Responsive grid: as many cards per row as fit with the full service
    # name and the test counts on one line (narrower cards truncated
    # "Champion" to "Cham…"); on a phone they stack.
    cards = [("Overall", None)] + [(TOOL_LABEL[t], t) for t in present]
    # Services whose tests only apply to datasets do not count for other
    # object types (see fairer/object_types.py); their card stays, greyed out.
    counted = [t for t in present if tools[t].get("applicable", True)] or present
    grid = st.grid("auto", min_column_width=240, border=True)
    for label, tool in cards:
        with grid.cell():
            if tool is None:
                score = mean(tools[t]["overall"] for t in counted)
                counts = {s: sum(tools[t]["counts"][s] for t in counted)
                          for s in ("pass", "partial", "fail")}
                help_text = ("Mean of the service scores – each service counts "
                             "equally, regardless of how many tests it runs.")
                if len(counted) < len(present):
                    help_text += " Services designed for datasets only are left out."
            else:
                score = tools[tool]["overall"]
                counts = tools[tool]["counts"]
                help_text = f"Average result of the {sum(counts.values())} {label} tests."
            st.metric(label, f"{score:.2f}", help=help_text)
            st.progress(score)
            st.caption(_count_line(counts))
            if tool is not None and not tools[tool].get("applicable", True):
                st.caption(
                    f"⚠️ {label} tests are designed for datasets, and this DOI is "
                    "registered as a publication (e.g. an article) – not counted in the "
                    "overall score."
                )


def _count_line(counts: dict) -> str:
    total = sum(counts.values())
    return (f"✅ {counts['pass']} · 🟡 {counts['partial']} · ❌ {counts['fail']}"
            f"  —  {total} tests")


def _dimension_chart(scores: dict) -> go.Figure:
    fig = go.Figure()
    for key, name in (("champion", FAIR_CHAMPION), ("fuji", F_UJI), ("fc", FAIR_CHECKER)):
        dims = scores.get(key, {})
        if not dims:
            continue
        values = [dims.get(f"{d.lower()}_score", 0) for d in DIMENSIONS]
        fig.add_trace(go.Bar(
            x=DIMENSIONS,
            y=values,
            name=name,
            marker_color=_CHART_COLORS[name],
            text=[f"{v:.2f}" for v in values],
            textposition="outside",
            hovertemplate=f"{name}<br>{{x}}: {{y:.2f}}<extra></extra>",
        ))
    fig.update_layout(
        barmode="group",
        yaxis_range=[0, 1.18],
        height=380,
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def full_table_height(rows: int) -> int:
    """Pixel height that shows every row of an st.dataframe.

    A dataframe shorter than its content scrolls on its own, which traps the
    mouse wheel while the page is being scrolled and hides the rows below the
    fold. Sizing it to its content avoids both.
    """
    return 35 * (max(rows, 1) + 1) + 3


def _checks_table(entries: list) -> None:
    if not entries:
        st.caption("No checks available.")
        return

    tools_present = [TOOL_LABEL[t] for t in TOOL_ORDER
                     if any(e["tool"] == t for e in entries)]

    c1, c2, c3 = st.columns(3)
    f_dim = c1.multiselect("Dimension", DIMENSIONS, default=DIMENSIONS)
    f_status = c2.multiselect(
        "Status", ["pass", "partial", "fail"],
        default=["pass", "partial", "fail"],
        format_func=lambda s: f"{STATUS_ICON[s]} {s}",
    )
    f_tool = c3.multiselect("Tool", tools_present, default=tools_present)

    filtered = [e for e in entries
                if e["dimension"] in f_dim
                and e["status"] in f_status
                and TOOL_LABEL[e["tool"]] in f_tool]
    filtered.sort(key=lambda e: (
        STATUS_ORDER[e["status"]],
        PRINCIPLE_ORDER.index(e["principle"]) if e["principle"] in PRINCIPLE_ORDER else len(PRINCIPLE_ORDER),
        TOOL_ORDER.index(e["tool"]),
    ))

    table = pd.DataFrame([{
        "Status": STATUS_ICON[e["status"]],
        "Dimension": e["dimension"],
        "Principle": e["principle"],
        "Check": e["label"],
        "Tool": TOOL_LABEL[e["tool"]],
        "Score": e["score"],
        "Finding": e["text"],
    } for e in filtered])

    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        height=full_table_height(len(table)),
        column_config={
            "Score": st.column_config.ProgressColumn("Score", format="percent"),
            "Finding": st.column_config.TextColumn("Finding", width="large"),
        },
    )
    st.caption(f"{len(filtered)} of {len(entries)} checks")


def _priorities(priorities: list) -> None:
    st.markdown("#### What to improve first")
    if not priorities:
        st.success("All checks passed – nothing to improve.")
        return

    high = [p for p in priorities if p["level"] == "high"]
    rest = [p for p in priorities if p["level"] != "high"]
    for p in high:
        _priority_block(p, expanded=True)
    if rest:
        for p in rest:
            with st.expander(_priority_header(p)):
                st.caption(p["advice"])


def _priority_header(p: dict) -> str:
    flagged = ", ".join(TOOL_LABEL[t] for t in p["tools_flagging"])
    return f"{LEVEL_ICON[p['level']]} {p['principle']} – {p['title']} (flagged by {flagged})"


def _priority_block(p: dict, expanded: bool) -> None:
    with st.container(border=True):
        st.markdown(_priority_header(p))
        st.caption(p["advice"])
