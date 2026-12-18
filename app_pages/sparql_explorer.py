import time

import streamlit as st
import pandas as pd

from fairer import config
from fairer.query_templates import (
    FAIR_DIMENSIONS,
    FAIR_QUERIES,
    FAIR_SERVICES,
    FAIR_TEMPLATE_DESCRIPTIONS,
    FAIR_TEMPLATE_GROUPS,
    METRICS_FILTER,
    RDI_HEALTH_QUERIES,
    RDI_HEALTH_TEMPLATE_DESCRIPTIONS,
    RDI_QUERIES,
    RDI_TEMPLATE_DESCRIPTIONS,
    RDI_TEMPLATE_GROUPS,
    build_metrics_query,
    metrics_filter_description,
)
from fairer.sparql_guard import MAX_ROWS, ReadOnlyQueryError, cap_rows, safe_query, strip_sort_and_limit
from fairer.triplestore import ALL_DATASETS, OXIGRAPH_URL, RDI_DATASETS, graph_iri, sparql_query

# Logical datasets (named graphs) available in the OxyGraph store:
# display name -> dataset name. "All RDI datasets" spans every RDI graph.
# The "demo" graph is a development dataset and only offered outside the
# public demo.
datasets = {
    "FAIR metric catalog": "FAIR_Metrics",
    "All RDI datasets": ALL_DATASETS,
    "e!DAL (IPK)": "e!DAL",
    "BonaRes (ZALF)": "bonares",
    "OpenAgrar (JKI)": "openagrar",
    "NSFI (Thünen)": "nsfi",
    "PUBLISSO (ZB MED)": "publisso",
}
if not config.demo:
    datasets["demo"] = "demo"


def dataset_graphs(dataset: str) -> list[str]:
    """Named graphs a query against `dataset` actually touches."""
    if dataset == ALL_DATASETS:
        return [graph_iri(name) for name in RDI_DATASETS]
    return [graph_iri(dataset)]

# Streamlit UI components
st.title("SPARQL Explorer")
st.markdown(
    "Run SPARQL queries against the FAIR evaluation data in our Oxigraph "
    "triple store. Pick a dataset, start from a template (or write your own "
    "query), and click **Execute Query** to see the results."
)

# Dataset picker: visible button chips in three groups, each in its own
# bordered box – the metric catalog, the combined "all RDI datasets" view
# and the individual RDI datasets. The current selection is marked with a
# check. (Radio groups cannot be visually split, so these are buttons.)
# The selection lives in session state and is updated via on_click, so the
# check mark is up to date right after a click (the callback's automatic
# rerun re-renders the chips).
FAIR_KEY = "FAIR metric catalog"
ALL_KEY = "All RDI datasets"
rdi_keys = [k for k in datasets if k not in (FAIR_KEY, ALL_KEY)]

st.session_state.setdefault("selected_dataset", FAIR_KEY)

def _select_dataset(label: str) -> None:
    st.session_state["selected_dataset"] = label

def _dataset_chip(label: str, col) -> None:
    active = st.session_state["selected_dataset"] == label
    marker = "✓ " if active else ""
    col.button(
        marker + label,
        key=f"dataset_chip_{label}",
        type="primary" if active else "secondary",
        on_click=_select_dataset,
        args=(label,),
        width="stretch",
    )

# Compact vertical rhythm inside the RDI dataset box, which is identified
# by its thin separator (hr.rdi-sep). Covers both possible spacing
# mechanisms (flex gap / block margins); no effect on other boxes.
# :has() needs a modern browser – older ones simply keep the default
# spacing.
st.markdown(
    """<style>
div[data-testid="stVerticalBlock"]:has(hr.rdi-sep) {
  gap: 0.25rem !important;
}
div[data-testid="stVerticalBlock"]:has(hr.rdi-sep) > div {
  margin-block-start: 0.25rem !important;
  margin-block-end: 0.25rem !important;
}
/* Selected chips render as primary buttons (FAIRagro green); dark text
   keeps them readable. */
div[data-testid="stButton"] button[kind="primary"] {
  color: #111 !important;
}
</style>""",
    unsafe_allow_html=True,
)

st.caption("Dataset:")
st.caption(
    "Choose which named graph to query: the FAIR metric catalog, all RDI "
    "datasets together, or one of the individual RDI datasets."
)
with st.container(border=True):
    _dataset_chip(FAIR_KEY, st)
# "All RDI datasets" and the individual RDIs are one group, so they share
# a box: the combined view on top, the singles below the separator.
# (st.* calls inside the with-block render into the container.)
with st.container(border=True):
    _dataset_chip(ALL_KEY, st)
    st.markdown(
        '<hr class="rdi-sep" style="margin: 0; border: none; height: 1px; '
        'background-color: var(--secondary-color, rgba(49, 50, 51, 0.2));">',
        unsafe_allow_html=True,
    )
    _cols = st.columns(len(rdi_keys))
    for _col, _key in zip(_cols, rdi_keys):
        _dataset_chip(_key, _col)

selected_dataset = st.session_state["selected_dataset"]
dataset = datasets[selected_dataset]

# Load the templates for the selected dataset, grouped by purpose (one
# bordered box of chips per group). Health-check templates are a group of
# their own, so there is no separate "category" picker.
is_fair = dataset == "FAIR_Metrics"
if is_fair:
    template_groups = FAIR_TEMPLATE_GROUPS
    template_queries = FAIR_QUERIES
    template_descriptions = FAIR_TEMPLATE_DESCRIPTIONS
else:
    template_groups = RDI_TEMPLATE_GROUPS
    template_queries = {**RDI_QUERIES, **RDI_HEALTH_QUERIES}
    template_descriptions = {**RDI_TEMPLATE_DESCRIPTIONS,
                             **RDI_HEALTH_TEMPLATE_DESCRIPTIONS}

graphs = ", ".join(f"`{g}`" for g in dataset_graphs(dataset))
if config.demo:
    st.caption(f"Querying `{selected_dataset}` in Oxigraph (read-only).")
else:
    st.caption(
        f"Querying `{selected_dataset}` ({graphs}) in Oxigraph "
        f"via {OXIGRAPH_URL}"
    )

# Template picker: every template visible as a button chip, grouped by
# purpose in bordered boxes. The selection lives in session state and is
# updated via on_click (same pattern as the dataset picker above). For the
# FAIR metric catalog the pseudo-template METRICS_FILTER (the two-axis
# filter below) is part of the selection as well.
available_templates = [name for _, names in template_groups for name in names]
if is_fair:
    available_templates.append(METRICS_FILTER)
if st.session_state.get("selected_template") not in available_templates:
    st.session_state["selected_template"] = available_templates[0]

def _select_template(name: str) -> None:
    st.session_state["selected_template"] = name

st.markdown("**Template query:**")
st.caption(
    "Choose a template as a starting point, edit the query if you want, "
    "and click the **Execute Query** button below."
)
for group_name, names in template_groups:
    with st.container(border=True):
        st.caption(group_name)
        _cols = st.columns(len(names))
    for _col, _name in zip(_cols, names):
        _active = st.session_state["selected_template"] == _name
        _marker = "✓ " if _active else ""
        _col.button(
            _marker + _name,
            key=f"template_chip_{_name}",
            type="primary" if _active else "secondary",
            on_click=_select_template,
            args=(_name,),
            width="stretch",
        )

# Metric filter (FAIR metric catalog only): dimension x service, "All"
# means no filter for that axis. Any combination is valid, e.g. the
# Findability metrics of F-UJI. Clicking a chip activates
# the filter as the current template; the check marks are only shown
# while the filter is the active template (the chosen combination is
# kept, so re-activating it restores the same axes). The chips are
# buttons (not radios) because a radio's option labels feed into its
# element ID, so a selection-dependent check mark in the label would
# change the ID and drop the widget state on every click.
if is_fair:
    st.session_state.setdefault("metrics_dim", "All")
    st.session_state.setdefault("metrics_svc", "All")

    def _select_metric(axis: str, option: str) -> None:
        st.session_state[f"metrics_{axis}"] = option
        st.session_state["selected_template"] = METRICS_FILTER

    def _metric_chip(option: str, col, axis: str) -> None:
        active = (
            st.session_state["selected_template"] == METRICS_FILTER
            and st.session_state[f"metrics_{axis}"] == option
        )
        marker = "✓ " if active else ""
        col.button(
            marker + option,
            key=f"metrics_chip_{axis}_{option}",
            type="primary" if active else "secondary",
            on_click=_select_metric,
            args=(axis, option),
            width="stretch",
        )

    with st.container(border=True):
        st.caption(METRICS_FILTER)
        st.caption(
            "List the metrics of a specific dimension and/or service instead "
            "– e.g. the Findability metrics of F-UJI."
        )
        st.caption("Dimension:")
        _cols = st.columns(5)
        for _col, _opt in zip(_cols, ["All", *[name for name, _ in FAIR_DIMENSIONS]]):
            _metric_chip(_opt, _col, "dim")
        st.caption("Service:")
        _cols = st.columns(4)
        for _col, _opt in zip(_cols, ["All", *[name for name, _ in FAIR_SERVICES]]):
            _metric_chip(_opt, _col, "svc")

    metrics_dim = st.session_state["metrics_dim"]
    metrics_svc = st.session_state["metrics_svc"]
    dim_arg = None if metrics_dim == "All" else metrics_dim
    svc_arg = None if metrics_svc == "All" else metrics_svc
else:
    dim_arg = None
    svc_arg = None


def _metrics_combo_label(dim, svc) -> str:
    """Short name for the active metric-filter combination."""
    if dim is None and svc is None:
        return "all metrics"
    if dim is not None and svc is not None:
        return f"{dim} metrics from {svc}"
    if dim is not None:
        return f"all {dim} metrics"
    return f"all {svc} metrics"

selected_template = st.session_state["selected_template"]

# Explain what the selected template does and derive its query
if selected_template == METRICS_FILTER:
    default_query = build_metrics_query(dim_arg, svc_arg)
    description = metrics_filter_description(dim_arg, svc_arg)
else:
    default_query = template_queries[selected_template]
    description = template_descriptions.get(selected_template)
if description:
    st.caption(description)

# Full-width query input box. In the public demo the input is validated
# as read-only, so the hint sits right next to the field.
if config.demo:
    st.caption(
        "Read-only: only SELECT, ASK, CONSTRUCT and DESCRIBE queries are allowed; "
        f"result sets are capped at {MAX_ROWS} rows. "
        "Write operations (INSERT, DELETE, LOAD, CLEAR, DROP, ...) and federated "
        "queries (SERVICE) are rejected."
    )
user_query = st.text_area("Enter your SPARQL query here or customize a template:", value=default_query, height=300)

# Initialize session state for query results and page number
if "query_results" not in st.session_state:
    st.session_state.query_results = None

# Function to execute SPARQL queries
def _results_to_frame(results: dict) -> pd.DataFrame:
    cols = results["head"]["vars"]
    rows = [
        {col: result.get(col, {}).get("value", None) for col in cols}
        for result in results["results"]["bindings"]
    ]
    return pd.DataFrame(rows, columns=cols)


def _sort_merged(df: pd.DataFrame, order_keys: list[tuple[str, bool]]) -> pd.DataFrame:
    cols = [k for k, _ in order_keys if k in df.columns]
    if not cols:
        return df
    tmp = df
    key_names = []
    ascending = []
    for i, (col, asc) in enumerate(order_keys):
        if col not in tmp.columns:
            continue
        numeric = pd.to_numeric(tmp[col], errors="coerce")
        key_name = f"__sort_key_{i}"
        tmp[key_name] = numeric if numeric.notna().sum() == tmp[col].notna().sum() else tmp[col]
        key_names.append(key_name)
        ascending.append(asc)
    return tmp.sort_values(by=key_names, ascending=ascending, na_position="last").drop(columns=key_names)


# ── Result table display ──────────────────────────────────────────────────────
# The grid renders text columns on a single line and auto-sizes them to the
# content (up to ~1000 px) — long titles and IRIs then push the score columns
# off-screen. So the displayed table gets fixed widths, shortened strings
# (with an ellipsis) and the compact numeric columns up front, so the scores
# stay visible without horizontal scrolling. Only the displayed copy is
# adjusted; the stored results (and the query itself) keep the full values.
TEXT_COLUMN_WIDTH = "large"  # 400 px: fits a full DOI IRI and ~55 characters
NUMERIC_MIN_WIDTH = 75       # px: the "small" width, enough for a value
TEXT_MAX_CHARS = 55          # ~the characters that fit in a 400 px cell


def _is_numeric_column(series: pd.Series) -> bool:
    """True if the column (mostly) parses as numbers.

    SPARQL literals arrive as strings, so a column of "0.234" values is a
    numeric column for display purposes; "10.4228/..." (DOIs) is not.
    """
    if pd.api.types.is_numeric_dtype(series):
        return True
    converted = pd.to_numeric(series, errors="coerce")
    non_null = series.notna()
    return bool(non_null.sum() and converted[non_null].notna().sum() >= 0.9 * non_null.sum())


def _prepare_results_table(df: pd.DataFrame):
    """Display frame + column config/order for st.dataframe (see above)."""
    numeric_cols = [col for col in df.columns if _is_numeric_column(df[col])]
    display = df.copy()
    config = {}
    for col in df.columns:
        if col in numeric_cols:
            display[col] = pd.to_numeric(display[col], errors="coerce")
            # Width covers the header name so it is not clipped:
            width = max(NUMERIC_MIN_WIDTH, int(len(str(col)) * 7) + 24)
            config[col] = st.column_config.NumberColumn(col, width=width)
        else:
            display[col] = display[col].map(
                lambda v: v[: TEXT_MAX_CHARS - 1] + "…"
                if isinstance(v, str) and len(v) > TEXT_MAX_CHARS
                else v
            )
            config[col] = st.column_config.TextColumn(col, width=TEXT_COLUMN_WIDTH)
    order = numeric_cols + [col for col in df.columns if col not in numeric_cols]
    return display, config, order


def execute_sparql_query(query: str) -> pd.DataFrame:
    if dataset == ALL_DATASETS:
        # Run per RDI graph and merge: a few publications live in more than
        # one RDI graph, and OxyGraph's FROM-union duplicates their rows,
        # which would inflate counts and averages. The top-level ORDER BY /
        # LIMIT are applied to the merged result instead, so the global
        # ranking and cap are correct.
        sub_query, order_keys, limit = strip_sort_and_limit(query)
        if sub_query.strip().upper().startswith("SELECT"):
            sub_query = cap_rows(sub_query, "SELECT")
        frames = []
        for name in RDI_DATASETS:
            if config.demo:
                # Validated read-only path: parser gate + result cap.
                frames.append(_results_to_frame(safe_query(name, sub_query)))
            else:
                frames.append(_results_to_frame(sparql_query(name, sub_query)))
        df = pd.concat(frames, ignore_index=True).drop_duplicates()
        if order_keys:
            df = _sort_merged(df, order_keys)
        if limit is not None and len(df) > limit:
            df = df.head(limit)
        if config.demo and len(df) > MAX_ROWS:
            df = df.head(MAX_ROWS)
        return df
    if config.demo:
        # Validated read-only path: parser gate + result cap.
        results = safe_query(dataset, query)
    else:
        results = sparql_query(dataset, query)
    return _results_to_frame(results)

# Execute Query button placed immediately after the query input
execute_query = st.button("Execute Query")

# Placeholder below the button that holds the whole results view: the
# settings summary, the row-cap notice, the page selector and the table.
results_placeholder = st.empty()

# Execute the query if the button is clicked
if execute_query:
    if user_query.strip():
        try:
            # Run the query and store the results plus the settings used in
            # session state: dataset, the template the query was built from,
            # the run time, and whether the query text was adjusted by hand
            # after the template (or filter) was picked.
            _template_label = (
                f"Metrics by dimension & service: {_metrics_combo_label(dim_arg, svc_arg)}"
                if selected_template == METRICS_FILTER
                else selected_template
            )
            _started = time.perf_counter()
            st.session_state.query_results = execute_sparql_query(user_query)
            st.session_state.query_elapsed = time.perf_counter() - _started
            st.session_state.query_meta = {
                "dataset": selected_dataset,
                "template": _template_label,
                "modified": user_query.strip() != default_query.strip(),
            }
            st.session_state["results_page"] = 1  # Reset to first page on new query
        except ReadOnlyQueryError as e:
            st.error(str(e))
        except Exception as e:
            st.error(f"An error occurred: {e}")

# Display query results if available
if st.session_state.query_results is not None:
    df = st.session_state.query_results
    total_rows = len(df)
    # Summary of the settings used for this result. "modified" flags
    # hand-edited query text, which no longer matches the template
    # (the template then only names the starting point).
    try:
        _meta = st.session_state.query_meta
    except AttributeError:
        _meta = None
    if _meta:
        _summary = [
            f"Dataset: {_meta['dataset']}",
            f"Template: {_meta['template']}",
            f"{total_rows} rows",
        ]
        try:
            _summary.append(f"{st.session_state.query_elapsed:.1f} s")
        except AttributeError:
            pass
        if _meta.get("modified"):
            _summary.append("query text modified from template")
    if _meta:
        _summary_line = " · ".join(_summary)
    else:
        _summary_line = None
    rows_per_page = 500  # Adjust as needed

    # st.empty() holds a single element, so the whole results view is a
    # child container: title, summary (subtitle above the table), row-cap
    # notice, page selector, table - shown and replaced as one unit.
    with results_placeholder.container():
        st.markdown("**Results:**")
        if _summary_line:
            st.caption(_summary_line)
        if config.demo and total_rows >= MAX_ROWS:
            st.caption(f"Results are capped at {MAX_ROWS} rows.")
        # The table comes first, the page selector below it (placeholder).
        table_slot = st.empty()
        if total_rows > rows_per_page:
            max_pages = -(-total_rows // rows_per_page)  # rounded up
            if st.session_state.get("results_page", 1) > max_pages:
                st.session_state["results_page"] = 1
            with st.container(horizontal_alignment="center"):
                page = st.pagination(max_pages, key="results_page")
            start_row = (page - 1) * rows_per_page
            st.caption(f"Rows {start_row + 1}–{min(start_row + rows_per_page, total_rows)} of {total_rows}")
            df = df.iloc[start_row:start_row + rows_per_page]
        _display, _config, _order = _prepare_results_table(df)
        table_slot.dataframe(
            _display,
            hide_index=True,
            width="stretch",
            column_config=_config,
            column_order=_order,
        )

# Footer
st.markdown("---")
