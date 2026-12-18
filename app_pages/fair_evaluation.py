import io
import os
import re
import threading
import zipfile
import hmac
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime  # For tracking start and end times

import requests
import streamlit as st  # Streamlit for UI rendering
from rdflib import Namespace
from requests.exceptions import ConnectTimeout

# Direct imports (no try/except) since these modules and attributes are guaranteed to exist
from fairer.Champion_evaluation import champion_evaluate_to_dict
from fairer.FUJI_evaluation import fuji_evaluate_to_list
from fairer.FC_evaluation import fairchecker_evaluate_to_list
from fairer.example_results import EXAMPLE_DOIS, load_example_graph

from fairer import config
from fairer.doi_to_dqv import create_dqv_representation  # Function to generate RDF representation
from fairer.rdf_utils import doi_from_input, extract_scores_from_rdf, normalize_doi_input  # Utility to extract scores from RDF
from fairer.overview_builder import build_overview
from fairer.stored_results import find_latest_runs, load_run
from fairer.results_ui import render_results
from fairer import service_health

# Per-session limit on how many DOIs may be evaluated (protects the
# external services from abuse, especially on public instances).
DOIS_PER_SESSION_LIMIT = 100

# Instance-wide limit on parallel evaluations (protects the external
# services from concurrent load, e.g. the heavy internal FUJI in the demo).
MAX_PARALLEL_EVALUATIONS = 2
evaluation_slots = threading.BoundedSemaphore(MAX_PARALLEL_EVALUATIONS)

DQV = Namespace("http://www.w3.org/ns/dqv#")

# Download label -> (rdflib serialization format, file extension)
FORMAT_MAPPING = {
    "Turtle": ("turtle", "ttl"),
    "XML": ("xml", "xml"),
    "N-Triples": ("nt", "nt"),
    "JSON-LD": ("json-ld", "jsonld"),
}


# ── RDF graph visualization ───────────────────────────────────────────────────
# Static plotly figure (no physics, no external JS beyond the plotly.js that
# Streamlit bundles): one row per FAIR dimension, one dot per measured metric
# colored by its score, and a small tick down to the service that measured
# it, so all services appear in one deterministic picture.
#
# App-wide color concept: score values use traffic-light colors — FAIRagro
# green for a full pass (1.0), yellow for partial, red for a fail (0.0) —
# which also carries the brand color. Each service gets a distinct color
# that is not one of those three, so service vs. result never confuses.
# Dimensions deliberately get no color: neutral gray structure only.
SCORE_GREEN = "#6ABF5C"
SCORE_YELLOW = "#f5d547"
SCORE_RED = "#e45756"
# Blue and purple read too alike at small node sizes, so Champion is brown —
# all three service hues are far apart from each other and from the
# traffic-light colors.
from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER, STORE_NAME  # noqa: E402
from fairer.score_colors import SERVICE_COLORS  # noqa: E402
_NEUTRAL = "#555867"
# Extra space inserted between the service blocks of a dimension row.
_SERVICE_GAP = 0.6
_METRIC_CODE_RE = re.compile(r"\(([A-Za-z]\d*(?:\.\d+)?[A-Za-z]?)\)")
_FONT = "Fira Sans, sans-serif"


def _value_color(value: float) -> str:
    """Traffic-light color for a 0-1 score: green = pass, red = fail."""
    if value >= 0.999:
        return SCORE_GREEN
    if value <= 0.001:
        return SCORE_RED
    return SCORE_YELLOW


def _resource_title(rdf_graph):
    """Human-readable name of the resource: the dc:title of the dataset
    node (only the dataset carries a title; the guard below keeps working
    for legacy graphs whose distribution node had one too)."""
    DCTERMS = Namespace("http://purl.org/dc/terms/")
    for subject, title in rdf_graph.subject_objects(DCTERMS.title):
        if "distribution" not in str(subject).lower():
            return str(title)
    return None


def build_rdf_graph_fig(rdf_graph, doi: str):
    """Static plotly figure of the DQV measurements of one DOI.

    Rows top to bottom: Findability, Accessibility, Interoperability,
    Reusability (only dimensions with data). Each row has a dimension node,
    one metric dot per measurement (colored by score, labeled by its FAIR
    code) and a tick to the service that produced it. Returns None if
    nothing to show.
    """
    import plotly.graph_objects as go
    from fairer.rdf_cache import FAIRAGRO, metrics_graph

    SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
    service_names = {
        str(FAIRAGRO["FAIRChecker"]): FAIR_CHECKER,
        str(FAIRAGRO["FAIRChampion"]): FAIR_CHAMPION,
        str(FAIRAGRO["FUJIAutomatedFAIRDataAssessmentTool"]): F_UJI,
    }

    # Metric IRI -> (dimension, short label, definition), from the static
    # metric catalog that backs the triplestore's FAIR_Metrics graph.
    metric_info: dict[str, dict] = {}
    for metric, _pred, dimension in metrics_graph.triples((None, DQV.inDimension, None)):
        metric_str = str(metric)
        if metric_str in metric_info:
            continue
        label_raw = str(next(metrics_graph.objects(metric, SKOS.altLabel), ""))
        match = _METRIC_CODE_RE.search(label_raw)
        if match:
            label = match.group(1)
        elif len(label_raw) <= 24:
            label = label_raw
        else:
            label = metric_str.rsplit("#", 1)[-1]
        # FUJI labels carry the "FsF-" tool prefix; the FAIRsFAIR metric id
        # without it is the canonical short form.
        if label.startswith("FsF-"):
            label = label[4:]
        metric_info[metric_str] = {
            "dimension": str(dimension).rsplit("#", 1)[-1],
            "label": label,
            "definition": str(next(metrics_graph.objects(metric, SKOS.definition), "")),
        }

    dim_definitions = {
        str(d).rsplit("#", 1)[-1]: str(next(metrics_graph.objects(d, SKOS.definition), ""))
        for s, p, d in metrics_graph.triples((None, DQV.inDimension, None))
    }

    resource_title = _resource_title(rdf_graph)

    per_dim: dict[str, list[dict]] = {
        d: [] for d in ("findability", "accessibility", "interoperability", "reusability")
    }
    for metric, value, tool in rdf_graph.query(
        """
        PREFIX dqv: <http://www.w3.org/ns/dqv#>
        PREFIX prov: <http://www.w3.org/ns/prov#>
        SELECT ?metric ?value ?tool WHERE {
            ?measurement a dqv:QualityMeasurement ;
                         dqv:isMeasurementOf ?metric ;
                         dqv:value ?value ;
                         prov:wasAttributedTo ?tool .
        }
        """
    ):
        info = metric_info.get(str(metric))
        if info is None:
            continue
        per_dim[info["dimension"]].append({
            "label": info["label"],
            "definition": info["definition"],
            "value": float(value.toPython()),
            "service": service_names.get(str(tool), str(tool).rsplit("#", 1)[-1]),
        })

    rows = [(d, per_dim[d]) for d in per_dim if per_dim[d]]
    if not rows:
        return None

    k = len(rows)
    doi_x, doi_y = -2.6, (k - 1) / 2
    dim_x = -1.4

    conn_x, conn_y, conn_h = [], [], []
    metric_x, metric_y, metric_color, metric_h, metric_data = [], [], [], [], []
    metric_label_x, metric_label_y, metric_label_t = [], [], []
    svc_dots: dict[str, list[tuple[float, float, str]]] = {}
    svc_ticks: dict[str, dict[str, list]] = {}
    dim_nodes_x, dim_nodes_y, dim_nodes_c, dim_nodes_h = [], [], [], []
    dim_label_x, dim_label_y, dim_label_t = [], [], []
    spines: list[tuple[float, float, str, str]] = []
    max_x = 0

    for r, (dim, items) in enumerate(rows):
        y = (k - 1) - r
        n = len(items)
        avg = sum(it["value"] for it in items) / n
        dim_nodes_x.append(dim_x)
        dim_nodes_y.append(y)
        dim_nodes_c.append(_NEUTRAL)
        dim_nodes_h.append(
            f"{dim.capitalize()} – average {avg:.2f} across {n} metrics\n\n"
            f"{dim_definitions.get(dim, '')}")
        dim_label_x.append(dim_x)
        dim_label_y.append(y + 0.24)
        dim_label_t.append(dim.capitalize())
        # Metrics sit in one block per service, with a small gap between the
        # blocks so the services stay visually apart within a dimension.
        blocks = [
            [it for it in items if it["service"] == s]
            for s in SERVICE_COLORS
            if any(it["service"] == s for it in items)
        ]
        row_end = (n - 1) + _SERVICE_GAP * (len(blocks) - 1) if n > 1 else 0.6
        spines.append((dim_x, row_end, _NEUTRAL, f"{dim.capitalize()} ({n} metrics)"))
        # None gaps between segments: a single line trace would otherwise
        # connect the end of one segment to the start of the next (visible
        # as stray diagonals between the dimension rows).
        conn_x.extend([doi_x, dim_x, None])
        conn_y.extend([doi_y, y, None])
        conn_h.extend([f"→ {dim.capitalize()}", f"→ {dim.capitalize()}", ""])
        max_x = max(max_x, row_end)
        mx = 0.0
        prev_svc = None
        for i, it in enumerate(it for block in blocks for it in block):
            if prev_svc is not None and prev_svc != it["service"]:
                mx += _SERVICE_GAP
            prev_svc = it["service"]
            metric_x.append(mx)
            metric_y.append(y)
            metric_color.append(_value_color(it["value"]))
            metric_h.append(
                f"{it['label']}\n\n{it['definition']}\n\nMeasured by {it['service']}: {it['value']}")
            # For the click details below the graph (fairer/results_ui.py).
            metric_data.append([it["label"], it["service"], it["value"], it["definition"]])
            metric_label_x.append(mx)
            # Stagger labels in two heights: rows can hold ~40 metrics, so
            # alternating lines halve the label density.
            metric_label_y.append(y + 0.24 if i % 2 == 0 else y + 0.48)
            metric_label_t.append(it["label"])
            # Each tick is an independent segment (None gap after it), so
            # plotly does not draw connecting lines between the ticks —
            # not within a row, and not between the dimension rows.
            svc_ticks.setdefault(it["service"], {"x": [], "y": []})
            ticks = svc_ticks[it["service"]]
            ticks["x"].extend([mx, mx, None])
            ticks["y"].extend([y, y - 0.30, None])
            svc_dots.setdefault(it["service"], []).append(
                (mx, y - 0.30, f"{it['service']} · {it['label']} = {it['value']}", metric_data[-1]))
            mx += 1.0

    fig = go.Figure()

    # Edges first (bottom of the z-order). One trace per dimension spine and
    # per service tick, because plotly line colors are per trace, not per
    # segment.
    for row_r, (x0, x1, color, hover) in enumerate(spines):
        y = (k - 1) - row_r
        fig.add_trace(go.Scatter(
            x=[x0, x1], y=[y, y], mode="lines",
            line=dict(color=color, width=2.5),
            # No hover/click on the spine: its end point lies on the last
            # metric dot and would catch clicks meant for that dot.
            hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(go.Scatter(
        x=conn_x, y=conn_y, mode="lines",
        line=dict(color="#6ABF5C", width=2),
        hovertext=conn_h, hoverinfo="text", showlegend=False,
    ))
    for svc, ticks in sorted(svc_ticks.items()):
        fig.add_trace(go.Scatter(
            x=ticks["x"], y=ticks["y"], mode="lines",
            line=dict(color=SERVICE_COLORS.get(svc, "#555867"), width=2),
            # No hover/click on the ticks: they start on the metric dot and
            # would catch its clicks; the service dot shows the same value.
            hoverinfo="skip", showlegend=False,
        ))

    # Service dots (one trace per service -> legend entries).
    for svc, pts in sorted(svc_dots.items()):
        fig.add_trace(go.Scatter(
            x=[p[0] for p in pts], y=[p[1] for p in pts], mode="markers",
            marker=dict(
                size=8, color=SERVICE_COLORS.get(svc, "#555867"),
                line=dict(width=1, color="#ffffff"),
            ),
            hovertext=[p[2] for p in pts], hoverinfo="text",
            customdata=[p[3] for p in pts],
            name=svc, legendgroup="service",
        ))

    # Metric dots, colored by score (traffic-light colors, explained in the
    # caption above the chart).
    fig.add_trace(go.Scatter(
        x=metric_x, y=metric_y, mode="markers",
        marker=dict(
            size=12, color=metric_color,
            line=dict(width=1, color="#ffffff"),
        ),
        hovertext=metric_h, hoverinfo="text", showlegend=False,
        customdata=metric_data,
    ))

    # Dimension nodes and the DOI node on top.
    fig.add_trace(go.Scatter(
        x=dim_nodes_x, y=dim_nodes_y, mode="markers",
        marker=dict(size=18, color=dim_nodes_c, line=dict(width=2, color="#ffffff")),
        hovertext=dim_nodes_h, hoverinfo="text", showlegend=False,
    ))
    doi_hover = f"DOI: {doi}"
    if resource_title:
        doi_hover = f"{resource_title}\n\nDOI: {doi}"
    fig.add_trace(go.Scatter(
        x=[doi_x], y=[doi_y], mode="markers",
        marker=dict(size=22, color="#6ABF5C", line=dict(width=2, color="#ffffff")),
        hovertext=[doi_hover], hoverinfo="text", showlegend=False,
    ))

    # Text labels last.
    fig.add_trace(go.Scatter(
        x=metric_label_x, y=metric_label_y, mode="text", text=metric_label_t,
        textfont=dict(size=9, color="#31333F", family=_FONT),
        hoverinfo="skip", showlegend=False,
    ))
    fig.add_trace(go.Scatter(
        x=dim_label_x, y=dim_label_y, mode="text", text=dim_label_t,
        textfont=dict(size=14, color="#17402c", family=_FONT),
        hoverinfo="skip", showlegend=False,
    ))

    fig.update_layout(
        template="plotly_white",
        height=420 + 130 * k,
        margin=dict(l=8, r=8, t=12, b=28),
        xaxis=dict(range=[doi_x - 1.0, max_x + 1.6], visible=False, showgrid=False),
        yaxis=dict(range=[-0.78, k - 1 + 0.62], visible=False, showgrid=False),
        hovermode="closest",
        legend=dict(
            orientation="h", x=1, xanchor="right", y=1.06,
            font=dict(family=_FONT, size=12),
        ),
        font=dict(family=_FONT),
    )
    return fig


def clear_results():
    """Reset all evaluation results and derived state.

    Note: the per-session DOI budget is intentionally not reset here, so it
    cannot be circumvented by repeatedly clearing results.
    """
    st.session_state["dqv_by_doi"] = {}
    st.session_state["scores_by_doi"] = {}
    st.session_state["selected_doi"] = None
    st.session_state["run_notes"] = []
    st.session_state.pop("stored_choice", None)


def _note(level: str, text: str) -> None:
    """Show a message of the running evaluation and keep it for the results
    view: the page reruns after an evaluation (to collapse the input form),
    which would otherwise drop it."""
    getattr(st, level)(text)
    st.session_state.setdefault("run_notes", []).append((level, text))


def _evaluate_live(dois, include_champion, include_fuji, include_fc) -> bool:
    """Run a live evaluation within the session budget and the parallel-run
    limit. Returns True when the evaluation ran."""
    if len(dois) > st.session_state["doi_budget"]:
        st.error(
            f"Session limit reached: a maximum of {DOIS_PER_SESSION_LIMIT} DOIs per browser session. "
            "Please open a new tab or session."
        )
        return False
    st.session_state["doi_budget"] -= len(dois)
    if not evaluation_slots.acquire(blocking=False):
        st.warning(
            f"{MAX_PARALLEL_EVALUATIONS} evaluations are already running in parallel on this instance. "
            "Please try again in a few seconds."
        )
        return False
    try:
        run_evaluation(dois, False, include_champion, include_fuji, include_fc)
    finally:
        evaluation_slots.release()
    return True


def _now_ts() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _service_failure_message(label: str, exc: Exception,
                             fresh_status: str | None = None, just_checked: bool = False) -> str:
    """Readable user-facing message for a failed service evaluation.

    fresh_status carries the (possibly just probed) status of the failed
    service; None means no status note is appended (e.g. the service reported
    "ok" in a still-current check, so the failure is likely transient or
    specific to this DOI).
    """
    if isinstance(exc, ConnectTimeout):
        message = (f"{label} did not respond in time (timeout) – the service may be "
                   "overloaded or down. Please try again later or look at one of the stored "
                   "examples (See an example).")
    else:
        text = str(exc)
        lowered = text.lower()
        if "unreachable" in lowered or "timeout" in lowered:
            message = (f"{label} is not reachable – the service appears to be down. "
                       "Please try again later or look at one of the stored examples (See an example).")
        else:
            match = re.search(r"status code (\d{3})|status (\d{3})|(\d{3}) (?:Client|Server) Error", text)
            if match:
                message = (f"{label} answered with HTTP {match.group(1) or match.group(2) or match.group(3)} "
                           "– the service is not working as expected. Please try again later "
                           "or look at one of the stored examples (See an example).")
            else:
                message = text if text.startswith(label) else f"{label} evaluation failed: {text}"
    if fresh_status:
        prefix = "Just checked" if just_checked else "Last service status check"
        message += f" ({prefix}: {fresh_status}.)"
    return message


def _probe_failed_service(svc_key: str) -> tuple[str | None, bool]:
    """On-failure health check: probe one service right after its evaluation failed.

    Returns (status, just_checked). A fresh probe is only run when no check
    result is current anymore (TTL window), so a failing service is probed at
    most once per window (the result is shared with all visitors).
    """
    entry = service_health.shared_health().get(svc_key)
    just_checked = False
    if not service_health.entry_is_current(entry):
        entry = service_health.check_one(svc_key)
        just_checked = True
    if entry["status"] == "ok":
        return None, just_checked
    return entry["status"], just_checked


# ── Session state ──────────────────────────────────────────────────────────────
if "evaluation_attempted" not in st.session_state:
    st.session_state["evaluation_attempted"] = False
if "dqv_by_doi" not in st.session_state:
    st.session_state["dqv_by_doi"] = {}
if "scores_by_doi" not in st.session_state:
    # Extracted dimension scores per DOI; computed once after evaluation, reused on every rerun
    st.session_state["scores_by_doi"] = {}
if "selected_doi" not in st.session_state:
    st.session_state["selected_doi"] = None
if "download_format" not in st.session_state:
    st.session_state["download_format"] = "Turtle"
if "doi_budget" not in st.session_state:
    st.session_state["doi_budget"] = DOIS_PER_SESSION_LIMIT

# All services are selected by default. A health check run on the Service
# Status page deselects the unavailable ones once; the user may re-select
# them (or deselect any service) afterwards – the checkbox state is then
# left untouched.
# (The checkboxes below are created without a value= argument on purpose:
# passing one together with a key that was set via the Session State API
# triggers Streamlit's "created with a default value" warning.)
for _key in ("include_fuji", "include_champion", "include_fc"):
    if _key not in st.session_state:
        st.session_state[_key] = True

# The shared service status (see fairer/service_health.py): an old result is
# refreshed in the background without blocking the page; a new result
# deselects unavailable services once (before the checkboxes are drawn).
service_health.ensure_fresh()
service_health.apply_health_to_selection()

# ── Header ─────────────────────────────────────────────────────────────────────
st.title("Evaluate a Publication")
st.caption("FAIR-ER – The FAIR Evaluation Repository")
st.markdown(
    "Evaluate the FAIRness of one or more publications: enter their DOIs, pick the "
    "evaluation services you want to run, and generate the evaluation. The results "
    "show the scores per FAIR dimension, every individual check, and the "
    "underlying RDF."
)

# ── Results: selector and chart ────────────────────────────────────────────────
selected_doi = None

# Results come first: after an evaluation the input form below is collapsed,
# so the results are what the visitor sees without scrolling.
for _level, _text in st.session_state.get("run_notes", []):
    getattr(st, _level)(_text)

if st.session_state["dqv_by_doi"]:
    doi_options = list(st.session_state["dqv_by_doi"].keys())
    if st.button("Clear results", help="Remove the results and open the input form again."):
        clear_results()
        st.rerun()

    # Initialize and clamp doi_index; it is the source of truth for the selected DOI
    if "doi_index" not in st.session_state:
        st.session_state["doi_index"] = 0
    st.session_state["doi_index"] = min(st.session_state["doi_index"], len(doi_options) - 1)
    st.session_state["selected_doi"] = doi_options[st.session_state["doi_index"]]

    # Only show selectbox and navigation if multiple DOIs
    if len(doi_options) > 1:
        st.selectbox(
            "Select DOI to view results:",
            doi_options,
            key="selected_doi",
            on_change=lambda: st.session_state.update({"doi_index": doi_options.index(st.session_state["selected_doi"])})
        )

        col1, col2 = st.columns([1, 1])
        with col1:
            if st.button("⬅ Previous") and st.session_state.doi_index > 0:
                st.session_state.doi_index -= 1
        with col2:
            if st.button("Next ➡") and st.session_state.doi_index < len(doi_options) - 1:
                st.session_state.doi_index += 1

    # Current selected DOI
    selected_doi = doi_options[st.session_state["doi_index"]]

    # Scores were extracted once after evaluation; the results section renders
    # summary cards, dimension chart, filterable checks table and priorities
    try:
        scores_by_metric = st.session_state["scores_by_doi"].get(selected_doi)
        if scores_by_metric is None:
            # Fallback, e.g. for a session that predates the scores cache
            scores_by_metric = extract_scores_from_rdf(st.session_state["dqv_by_doi"][selected_doi])
            st.session_state["scores_by_doi"][selected_doi] = scores_by_metric
        _graph = st.session_state["dqv_by_doi"][selected_doi]
        render_results(
            build_overview(_graph),
            scores_by_metric,
            selected_doi,
            title=_resource_title(_graph),
            graph_fig=build_rdf_graph_fig(_graph, selected_doi),
        )
    except Exception as e:
        st.error(f"Failed to render results for {selected_doi}: {e}")
elif st.session_state["evaluation_attempted"]:
    st.warning("No valid chart available.")

# ── Results: RDF download ──────────────────────────────────────────────────────
# The RDF graph itself is shown in the results view (tab "Per metric").
rdf_graph = st.session_state["dqv_by_doi"].get(selected_doi) if selected_doi else None

if rdf_graph is not None:
    # Primary buttons with dark text: keeps the green fill readable (as before).
    st.markdown(
        """<style>
div[data-testid="stButton"] button[kind="primary"] {
  color: #111 !important;
}
</style>""",
        unsafe_allow_html=True,
    )
    with st.expander("Download the results as RDF"):
        download_format = st.selectbox(
            "Select the format to download the RDF representation:",
            list(FORMAT_MAPPING.keys()),
            index=0
        )
        selected_format, file_extension = FORMAT_MAPPING[download_format]
        try:
            st.download_button(
                label=f"Download RDF Graph for {selected_doi}",
                data=rdf_graph.serialize(format=selected_format),
                file_name=f"rdf_graph_{selected_doi.replace('/', '_')}.{file_extension}",
                mime="text/plain"
            )
        except Exception as e:
            st.error(f"Failed to serialize RDF graph: {e}")

        # Download all files if multiple DOIs exist
        if len(st.session_state["dqv_by_doi"]) > 1:
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zipf:
                for doi, graph in st.session_state["dqv_by_doi"].items():
                    try:
                        zipf.writestr(
                            f"rdf_graph_{doi.replace('/', '_')}.{file_extension}",
                            graph.serialize(format=selected_format),
                        )
                    except Exception as e:
                        st.warning(f"Skipping {doi} due to serialization error: {e}")
            zip_buffer.seek(0)

            st.download_button(
                label="Download All RDF Graphs as ZIP",
                data=zip_buffer,
                file_name="all_dqv_files.zip",
                mime="application/zip"
            )


# ── Evaluation ─────────────────────────────────────────────────────────────────
def run_evaluation(dois, development_mode, include_champion, include_fuji, include_fc):
    """Evaluate DOIs sequentially; the three services run in parallel per DOI.

    development_mode: use the stored example results instead of the services.
    """
    status_box = st.empty()
    log_box = st.empty()
    progress = st.progress(0)
    total = len(dois)
    # Services dropped mid-run: when a service fails and the on-failure probe
    # reports it not ok, the remaining DOIs skip it instead of failing again.
    # (The checkbox state is left untouched – the next run starts with the
    # user's selection.)
    disabled_by_probe: set = set()

    for idx, current_doi in enumerate(dois, start=1):
        status_box.info(f"Processing DOI {idx}/{total}: {current_doi}")

        champion_result_used = None
        fuji_result_used = None
        fc_result_used = None

        if development_mode:
            # Stored results: use the stored DQV graph for this DOI
            # (one per stored example, filtered to the selected services).
            # No network traffic at all – DataCite included.
            example_graph = load_example_graph(
                current_doi,
                include_champion=include_champion,
                include_fuji=include_fuji,
                include_fc=include_fc,
            )
            if example_graph is None:
                _note("error", 
                    f"No stored results for {current_doi}."
                )
                progress.progress(int(idx / total * 100))
                continue
            st.session_state["dqv_by_doi"][current_doi] = example_graph
            st.session_state["scores_by_doi"][current_doi] = extract_scores_from_rdf(example_graph)
            st.session_state["selected_doi"] = current_doi
            log_box.success(f"Finished DOI {idx}/{total}: {current_doi} (stored example)")
            progress.progress(int(idx / total * 100))
            continue

        else:
            def _champion_task(doi_1):
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FAIR Champion start for DOI: {doi_1}")
                result, error = champion_evaluate_to_dict(doi_1)
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FAIR Champion end for DOI: {doi_1}")
                if error:
                    raise RuntimeError(error)
                return result

            def _fuji_task(doi_2):
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FUJI start for DOI: {doi_2}")
                res = fuji_evaluate_to_list(doi_2)
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FUJI end for DOI: {doi_2}")
                return res

            def _fc_task(doi_3):
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FC start for DOI: {doi_3}")
                res = fairchecker_evaluate_to_list(doi_3)
                print(f"[{_now_ts()}] [Thread {threading.current_thread().name}] FC end for DOI: {doi_3}")
                return res

            with ThreadPoolExecutor(max_workers=3) as executor:
                futures = {}
                if include_champion and "champion" not in disabled_by_probe:
                    futures["champion"] = executor.submit(_champion_task, current_doi)
                if include_fuji and "fuji" not in disabled_by_probe:
                    futures["fuji"] = executor.submit(_fuji_task, current_doi)
                if include_fc and "fc" not in disabled_by_probe:
                    futures["fc"] = executor.submit(_fc_task, current_doi)

                if not futures:
                    log_box.info(
                        f"Skipping DOI {idx}/{total}: {current_doi} – no active "
                        "evaluation services left in this run."
                    )
                    progress.progress(int(idx / total * 100))
                    continue

                # All three tasks share the same error contract:
                # success → return value, failure → raise RuntimeError or ConnectTimeout
                for key, label in [("champion", FAIR_CHAMPION), ("fuji", F_UJI), ("fc", FAIR_CHECKER)]:
                    if key not in futures:
                        continue
                    try:
                        result = futures[key].result()
                        if key == "champion":
                            champion_result_used = result
                        elif key == "fuji":
                            fuji_result_used = result
                        else:
                            fc_result_used = result
                    except Exception as e:
                        fresh_status, just_checked = _probe_failed_service(key)
                        _note("error", _service_failure_message(label, e, fresh_status, just_checked))
                        if fresh_status is not None:
                            disabled_by_probe.add(key)
                            log_box.info(
                                f"{label} is currently {fresh_status} – it will be "
                                "skipped for the remaining DOIs of this run."
                            )

        # If any result exists for this DOI, build the graph and extract its scores once
        if champion_result_used or fuji_result_used or fc_result_used:
            try:
                now = datetime.now()
                dqv_representation = create_dqv_representation(
                    doi=current_doi,
                    champion_evaluation_result=champion_result_used or {},
                    fuji_evaluation_result=fuji_result_used or {},
                    fc_evaluation_result=fc_result_used or {},
                    start_time=now,
                    end_time=now,
                )
                st.session_state["dqv_by_doi"][current_doi] = dqv_representation
                st.session_state["scores_by_doi"][current_doi] = extract_scores_from_rdf(dqv_representation)
                st.session_state["selected_doi"] = current_doi

                log_box.success(f"Finished DOI {idx}/{total}: {current_doi}")
            except Exception as e:
                _note("error", f"Failed to process RDF representation for {current_doi}: {e}")
        else:
            _note("error", f"No scores returned for DOI: {current_doi}")

        progress.progress(int(idx / total * 100))

    status_box.success("All requested DOIs processed.")


# ── Deep link: prefill DOIs from the URL ──────────────────────────────────────
# External sites (e.g. a publication search) can link to this page with one
# or more DOIs, e.g. .../fair_evaluation?doi=10.5447/ipk/2020/31 (repeat
# `doi=` for several). The DOIs are only filled into the input field – the
# visitor still picks the services and starts the evaluation. The parameter is
# removed afterwards so later reruns do not overwrite the visitor's edits.
# With `show=stored` (used by the Browse Publications page) the latest stored
# results are shown right away; DOIs without stored results are prefilled.
MAX_LINKED_DOIS = 10
_linked_dois = []
for _raw in st.query_params.get_all("doi"):
    for _part in re.split(r"[,\s]+", _raw):
        _doi = doi_from_input(_part)[0] if _part.strip() else None
        if _doi and _doi not in _linked_dois:
            _linked_dois.append(_doi)
_show_stored = st.query_params.get("show") == "stored"
if "show" in st.query_params:
    del st.query_params["show"]
# The Browse Publications page hands over its selection in the session.
_opened = st.session_state.pop("open_stored_dois", None)
if _opened:
    _linked_dois, _show_stored = list(_opened), True
if "doi" in st.query_params or _opened:
    if "doi" in st.query_params:
        del st.query_params["doi"]
    if _linked_dois and _show_stored:
        clear_results()
        _stored = find_latest_runs(_linked_dois[:MAX_LINKED_DOIS])
        for _doi, _run in _stored.items():
            _graph = load_run(_doi, _run)
            if _graph is None:
                continue
            st.session_state["dqv_by_doi"][_doi] = _graph
            st.session_state["scores_by_doi"][_doi] = extract_scores_from_rdf(_graph)
            st.session_state["run_notes"].append(
                ("info", f"{_doi}: stored results from {_run['start'][:10]}.")
            )
        _missing = [d for d in _linked_dois[:MAX_LINKED_DOIS] if d not in st.session_state["dqv_by_doi"]]
        if _missing:
            st.session_state["doi_input"] = "\n".join(_missing)
            st.session_state["run_notes"].append(
                ("warning", f"No stored results for {', '.join(_missing)} – filled in below for a new evaluation.")
            )
        st.session_state["doi_index"] = 0
        st.rerun()
    elif _linked_dois:
        st.session_state["doi_input"] = "\n".join(_linked_dois[:MAX_LINKED_DOIS])
        st.info(
            ("DOIs" if len(_linked_dois) > 1 else "DOI")
            + " from the link filled in below – choose the evaluation services and "
            "start the evaluation."
            + (f" Only the first {MAX_LINKED_DOIS} DOIs were taken over." if len(_linked_dois) > MAX_LINKED_DOIS else "")
        )
    else:
        st.warning("The link contained no valid DOI.")

# ── UI: inputs ─────────────────────────────────────────────────────────────────
# The form is collapsed while results are shown and opens again when the
# results are cleared (or when the visitor opens it for a new evaluation).
_just_evaluated = False
_has_results = bool(st.session_state["dqv_by_doi"])
with st.expander(
    "New evaluation" if _has_results else "Evaluate publications",
    expanded=not _has_results or bool(_linked_dois),
):
    # Two separate ways in: the stored examples show results instantly (no
    # service traffic, nothing to configure); own DOIs are always evaluated
    # live by the selected services.
    st.markdown("##### See an example")
    st.caption(
        "Stored evaluations of three publications by all three services – shown "
        "instantly, without calling the services."
    )
    _example_cols = st.columns(len(EXAMPLE_DOIS))
    for _col, (_label, _doi) in zip(_example_cols, EXAMPLE_DOIS.items()):
        if _col.button(_label, key=f"example_{_label}", width="stretch"):
            clear_results()
            st.session_state["evaluation_attempted"] = True
            _just_evaluated = True
            # Stored example: no service traffic, so no slot and no DOI budget
            run_evaluation([_doi], True, True, True, True)

    st.divider()
    st.markdown("##### Evaluate your own DOIs")
    data_dois_text = st.text_area(
        "DOI(s), one per line",
        key="doi_input",
        placeholder="10.4228/d7y2-tw27\n10.5447/ipk/2020/31",
        height=120,
    )
    # Only DOIs are evaluated: a DOI inside a link (e.g. a repository page)
    # is pulled out, anything else is dropped before any request is made.
    data_dois, _pulled, _rejected = [], [], []
    for _line in data_dois_text.splitlines():
        if not _line.strip():
            continue
        _doi, _extracted = doi_from_input(_line)
        if _doi is None:
            _rejected.append(_line.strip())
        elif _doi not in data_dois:
            data_dois.append(_doi)
            if _extracted:
                _pulled.append(f"`{_doi}`")
    if _pulled:
        st.caption("DOI taken from the link: " + ", ".join(_pulled))
    if _rejected:
        st.warning(
            "Not a DOI, skipped: " + ", ".join(f"`{_r[:80]}`" for _r in _rejected)
            + ". Enter DOIs such as 10.5447/ipk/2020/31 or https://doi.org/10.5447/ipk/2020/31."
        )

    # One-line warning when the shared status check found problems.
    _health = service_health.shared_health()
    _health_problems = [
        f"{service_health.HEALTH_ICONS[_h['status']]} {service_health.SERVICE_NAMES[_k]} ({_h['status']})"
        for _k, _h in _health.items()
        if _h["status"] != "ok"
    ]
    if _health_problems:
        _checked = service_health.ago(max(_h["checked_at"] for _h in _health.values()))
        st.warning(
            f"Service status (checked {_checked}): {', '.join(_health_problems)} – "
            "unavailable services are deselected below (you can re-enable them); "
            "see the Service Status page.",
            icon=":material/warning:",
        )

    # Checkboxes to select the evaluation services
    st.caption("Select the evaluation services to run for every DOI:")
    include_champion = st.checkbox(
        FAIR_CHAMPION,
        key="include_champion",
        help=(
            "FAIR Champion is the successor of the deprecated FAIR Evaluation Services (FES). "
            "It runs the core OSTrails tests (Gen3 FAIR metrics) against a "
            "publication's metadata to check compliance with the FAIR principles."
        ),
    )
    include_fuji = st.checkbox(
        F_UJI,
        key="include_fuji",
        help=(
            "F-UJI, the Automated FAIR Data Assessment Tool ('UJI' means 'test' in Malay), "
            "programmatically assesses the FAIRness of a publication based on the FAIRsFAIR Data Object "
            "Assessment Metrics."
        ),
    )
    include_fc = st.checkbox(
        FAIR_CHECKER,
        key="include_fc",
        help=(
            "FAIR-Checker inspects a publication's metadata for FAIR-relevant signals "
            "(identifiers, licenses, vocabularies, provenance, etc.) and reports a "
            "score per FAIR principle."
        ),
    )

    st.caption(
        "**Generate FAIR Evaluation** runs the selected services live for all "
        "entered DOIs; this can take a minute per DOI."
    )
    if st.button("Generate FAIR Evaluation", type="primary"):
        # Always reset on click to avoid showing stale results if the evaluation fails
        clear_results()
        st.session_state["evaluation_attempted"] = True

        dois_to_process = list(data_dois)

        if dois_to_process and len(dois_to_process) > st.session_state["doi_budget"]:
            st.error(
                f"Session limit reached: a maximum of {DOIS_PER_SESSION_LIMIT} DOIs per browser session. "
                "Please open a new tab or session."
            )
        elif not (include_champion or include_fuji or include_fc):
            st.warning("Please select at least one evaluation service.")
        elif dois_to_process:
            # Ask first when the store already holds results for some DOIs.
            _stored = find_latest_runs(dois_to_process)
            if _stored:
                st.session_state["stored_choice"] = {
                    "dois": dois_to_process,
                    "stored": _stored,
                    "services": (include_champion, include_fuji, include_fc),
                }
            else:
                _just_evaluated = _evaluate_live(
                    dois_to_process, include_champion, include_fuji, include_fc
                )
        else:
            st.warning("Please enter at least one DOI.")

    # Results for some DOIs are already stored: show them or evaluate anew.
    _choice = st.session_state.get("stored_choice")
    if _choice:
        _stored = _choice["stored"]
        _lines = "\n".join(
            f"- **{_doi}** – {_run['start'][:10]}, "
            f"{', '.join(_run['services']) or 'no service results'}"
            for _doi, _run in _stored.items()
        )
        _n = len(_stored)
        st.info(
            f"{'This publication has' if _n == 1 else f'{_n} of these publications have'} "
            f"already been evaluated; the latest stored results are from:\n\n{_lines}\n\n"
            "Show the stored results, or evaluate again with the selected services?"
        )
        _show_col, _new_col = st.columns(2)
        _show = _show_col.button("Show stored results", type="primary", width="stretch")
        _new = _new_col.button("Evaluate again", width="stretch")
        if _show or _new:
            del st.session_state["stored_choice"]
            clear_results()
            st.session_state["evaluation_attempted"] = True
            _live = list(_choice["dois"])
            if _show:
                for _doi, _run in _stored.items():
                    _graph = load_run(_doi, _run)
                    if _graph is None:
                        continue  # could not be loaded: evaluate it live instead
                    st.session_state["dqv_by_doi"][_doi] = _graph
                    st.session_state["scores_by_doi"][_doi] = extract_scores_from_rdf(_graph)
                    st.session_state["selected_doi"] = _doi
                    st.session_state.setdefault("run_notes", []).append(
                        ("info", f"{_doi}: stored results from {_run['start'][:10]}, not evaluated again.")
                    )
                    _live.remove(_doi)
                _just_evaluated = True
            if _live:
                _just_evaluated = _evaluate_live(_live, *_choice["services"]) or _just_evaluated

# After an evaluation, rerun once so the results move to the top and the form
# collapses (messages of the run are kept in run_notes).
if _just_evaluated and st.session_state["dqv_by_doi"]:
    st.rerun()

# --- Upload to Oxigraph (demo graph) ---
# Only offered when UPLOAD_PASSWORD is set in the environment (secure by
# default); without it the section is left out entirely. Never shown in
# public demo mode.
UPLOAD_PASSWORD = os.environ.get("UPLOAD_PASSWORD", "")
if st.session_state["dqv_by_doi"] and not config.demo and UPLOAD_PASSWORD:
    st.markdown("---")
    st.subheader(f"Save results to {STORE_NAME}")

    from fairer import triplestore

    OXYGRAPH_DATASET = "demo"  # fixed on purpose: never taken from user input

    upload_allowed = bool(st.session_state.get("upload_authed"))
    if not upload_allowed:
        upload_pw = st.text_input("Upload password", type="password", key="upload_pw_input")
        if upload_pw:
            if hmac.compare_digest(upload_pw.encode("utf-8"), UPLOAD_PASSWORD.encode("utf-8")):
                st.session_state["upload_authed"] = True
                st.rerun()
            else:
                st.error("Wrong password.")

    if upload_allowed:
        n_results = len(st.session_state["dqv_by_doi"])
        st.caption(f"Adds the {n_results} evaluation(s) shown above to the example data in {STORE_NAME}.")
        clear_before_upload = st.checkbox(
            "Delete all existing example data first (cannot be undone)",
            value=False,
        )

        if st.button(f"⬆ Save {n_results} evaluation(s) to {STORE_NAME}"):
            import requests as _requests

            clear_ok = True

            # Optionally clear all existing data in the demo graph first
            if clear_before_upload:
                try:
                    triplestore.clear_graph(OXYGRAPH_DATASET)
                except _requests.HTTPError as e:
                    print(f"[upload] clear failed: HTTP {e.response.status_code}: {e.response.text[:300]}")
                    st.error(f"Could not delete the existing example data (HTTP {e.response.status_code}).")
                    clear_ok = False
                except _requests.RequestException as e:
                    print(f"[upload] clear failed: {e}")
                    st.error(f"Could not delete the existing example data: {STORE_NAME} is not reachable.")
                    clear_ok = False

            if clear_ok:
                upload_results = []
                progress_oxigraph = st.progress(0)

                for i, (doi, rdf_g) in enumerate(st.session_state["dqv_by_doi"].items(), start=1):
                    try:
                        turtle_data = rdf_g.serialize(format="turtle")
                        triplestore.upload_graph(
                            OXYGRAPH_DATASET,
                            turtle_data.encode("utf-8") if isinstance(turtle_data, str) else turtle_data,
                            content_type="text/turtle",
                        )
                        upload_results.append(("success", doi, ""))
                    except _requests.HTTPError as e:
                        print(f"[upload] {doi}: HTTP {e.response.status_code}: {e.response.text[:300]}")
                        upload_results.append(("error", doi, f"HTTP {e.response.status_code}"))
                    except Exception as e:
                        print(f"[upload] {doi}: {e}")
                        upload_results.append(("error", doi, "upload failed (see server log)"))

                    progress_oxigraph.progress(int(i / n_results * 100))

                success_count = sum(1 for r in upload_results if r[0] == "success")
                error_count = len(upload_results) - success_count

                if success_count:
                    st.success(f"✅ {success_count} of {n_results} evaluation(s) saved.")
                if error_count:
                    st.error(f"❌ {error_count} evaluation(s) could not be saved.")
                    with st.expander("Details"):
                        for status, doi, detail in upload_results:
                            if status == "error":
                                st.write(f"**{doi}**: {detail}")

# Footer
st.markdown("---")