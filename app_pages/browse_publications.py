"""Browse all publications in the store and open their stored results.

One row per publication (dcat:Dataset node) of every RDI graph: title, DOI,
RDI, registry type, date of the latest evaluation and the overall score.
Selecting a row opens the "Evaluate a Publication" page with the stored
results of that DOI (no new evaluation).
"""
import pandas as pd
import streamlit as st

from fairer import rdi_insights
from fairer import triplestore as ts
from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER
from fairer.object_types import DATASET, OTHER, object_kind, registry_type
from fairer.rdi_scores import RDI_DATASETS, rdi_short_name

SERVICE_COLUMNS = [FAIR_CHAMPION, F_UJI, FAIR_CHECKER]
KIND_LABEL = {DATASET: "Dataset", OTHER: "Other publication"}

_META_QUERY = """PREFIX dcat: <http://www.w3.org/ns/dcat#>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX dqv: <http://www.w3.org/ns/dqv#>
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?doi (SAMPLE(?t) AS ?title) (SAMPLE(?ty) AS ?type) (MAX(?start) AS ?last) WHERE {
  ?doi a dcat:Dataset .
  OPTIONAL { ?doi dcterms:title ?t }
  OPTIONAL { ?doi dcterms:type ?ty }
  OPTIONAL {
    ?doi dqv:hasQualityMetadata ?qm .
    ?qm prov:wasGeneratedBy ?act .
    ?act prov:startedAtTime ?start .
  }
}
GROUP BY ?doi"""


@st.cache_data(ttl=600, show_spinner="Loading publications from the store …")
def load_publications() -> pd.DataFrame:
    rows = []
    for display_name, dataset in RDI_DATASETS.items():
        if dataset is None:
            continue
        try:
            meta = ts.sparql_query(dataset, _META_QUERY, timeout=120)["results"]["bindings"]
            matrix, _ = rdi_insights.get_matrix(dataset)
        except Exception as exc:  # one unreachable RDI must not hide the others
            st.warning(f"{rdi_short_name(display_name)}: could not be loaded ({exc}).")
            continue
        # Per DOI and service: mean over the metrics; overall: mean over the
        # services (each service counts equally, as on the result cards).
        per_service = (matrix.groupby(["doi", "service"])["value"].mean()
                       .unstack("service") if not matrix.empty else pd.DataFrame())
        for b in meta:
            doi = b["doi"]["value"].removeprefix("https://doi.org/")
            raw_type = b.get("type", {}).get("value")
            row = {
                "Title": b.get("title", {}).get("value") or "",
                "DOI": doi,
                "RDI": rdi_short_name(display_name),
                "Type": KIND_LABEL.get(object_kind(raw_type), "Unclear type"),
                "Registered as": registry_type(raw_type) or "",
                "Evaluated": (b.get("last", {}).get("value") or "")[:10],
            }
            services = per_service.loc[doi] if doi in per_service.index else None
            values = []
            for name in SERVICE_COLUMNS:
                value = services.get(name) if services is not None else None
                value = None if value is None or pd.isna(value) else float(value)
                row[name] = value
                if value is not None:
                    values.append(value)
            row["Overall"] = sum(values) / len(values) if values else None
            rows.append(row)
    return pd.DataFrame(rows, columns=[
        "Title", "DOI", "RDI", "Type", "Registered as", "Evaluated",
        "Overall", *SERVICE_COLUMNS,
    ])


st.title("Browse Publications")
st.markdown(
    "All publications assessed for the FAIRagro RDIs. Search and filter the list, "
    "then select a row to open its stored results – with all charts, checks and "
    "recommendations – without evaluating it again."
)

table = load_publications()
if table.empty:
    st.info("No publications found in the store.")
    st.stop()

# ── Filters ────────────────────────────────────────────────────────────────────
# All filters are bound to the URL (?q=soil&rdis=BonaRes&...), so a filtered
# list can be linked and shared; RDI Details links here with ?rdis=<RDI>.
# ("rdis", not "rdi": RDI Details already uses that key for its picker.)
search = st.text_input("Search title or DOI", placeholder="e.g. soil, 10.20387/…",
                       key="q", bind="query-params")
rdis = sorted(table["RDI"].unique())
f_rdi = st.pills("RDI", rdis, selection_mode="multi", default=rdis,
                 key="rdis", bind="query-params") or []
types = [t for t in ("Dataset", "Other publication", "Unclear type") if t in set(table["Type"])]
c1, c2 = st.columns(2)
with c1:
    f_type = st.pills("Type", types, selection_mode="multi", default=types,
                      key="type", bind="query-params") or []
with c2:
    f_score = st.slider("Overall score", 0.0, 1.0, (0.0, 1.0), step=0.05,
                        key="score", bind="query-params")

view = table[table["RDI"].isin(f_rdi) & table["Type"].isin(f_type)]
if search.strip():
    needle = search.strip().lower()
    view = view[view["Title"].str.lower().str.contains(needle, regex=False)
                | view["DOI"].str.lower().str.contains(needle, regex=False)]
in_range = view["Overall"].between(f_score[0], f_score[1])
if f_score == (0.0, 1.0):
    in_range |= view["Overall"].isna()  # unfiltered: keep unscored rows too
view = view[in_range].sort_values(["Overall", "Title"], ascending=[False, True], na_position="last")

st.caption(f"{len(view)} of {len(table)} publications · select a row to open its results")

# ── Table ──────────────────────────────────────────────────────────────────────
score_column = {"format": "%.2f", "min_value": 0.0, "max_value": 1.0}
selection = st.dataframe(
    view.reset_index(drop=True),
    width="stretch",
    hide_index=True,
    height=min(35 * (len(view) + 1) + 3, 600),
    on_select="rerun",
    selection_mode="single-row",
    key="browse_table",
    column_config={
        "Title": st.column_config.TextColumn("Title", width="large"),
        "Overall": st.column_config.ProgressColumn("Overall", **score_column),
        **{name: st.column_config.NumberColumn(name, format="%.2f") for name in SERVICE_COLUMNS},
    },
)

selected_rows = selection.selection.rows if selection else []
if selected_rows:
    doi = view.reset_index(drop=True).iloc[selected_rows[0]]["DOI"]
    # Picked up by the evaluation page, which shows the stored results. The
    # selection is dropped so coming back here does not jump away again.
    st.session_state["open_stored_dois"] = [doi]
    del st.session_state["browse_table"]
    st.switch_page("app_pages/fair_evaluation.py")

st.caption(
    "Overall = mean of the service scores (each service counts equally). "
    f"{FAIR_CHAMPION} is left out for DOIs registered as a publication type such as "
    "a journal article, since its tests are designed for datasets. "
    "\"Unclear type\": the registry gives no type, or one that is neither a dataset "
    "nor a clear publication type; these count as datasets."
)
