import re
from html import escape

import streamlit as st

from fairer import config
from fairer.metrics_catalog import build_catalog

st.title("About FAIR-ER")
st.write(
    "FAIR-ER (FAIR Evaluation Repository) is designed to provide tools and resources for FAIR data "
    "evaluation. It supports agricultural research by enabling users to assess and improve the "
    "FAIRness of their data."
)

st.subheader("Features")
st.caption("What the individual pages of this app can do.")
features = (
    "    - **RDI Overview**: How FAIR the FAIRagro research data infrastructures (RDIs) are, side by\n"
    "      side – per FAIR dimension and as an overall ranking.\n"
    "    - **RDI Details**: The scores of one RDI with metric-level detail, FAIR-principle grouping and\n"
    "      cross-service agreement analysis.\n"
    "    - **Browse Publications**: Search and filter all assessed publications and open their stored\n"
    "      results.\n"
    "    - **Evaluate a Publication**: Assess the FAIRness of one or more publications by DOI with three\n"
    "      independent tools (FAIR Champion, F-UJI and FAIR-Checker), compare their scores per FAIR\n"
    "      dimension, and download the results as RDF using the Data Quality Vocabulary (Turtle, RDF/XML,\n"
    "      N-Triples or JSON-LD).\n"
)
if config.demo:
    features += (
        "    - **SPARQL Explorer**: Query and explore the linked data of the FAIR metrics and the evaluated\n"
        "      repositories (read-only).\n"
    )
else:
    features += (
        "    - **SPARQL Explorer**: Query and explore the linked data of the FAIR metrics and the evaluated\n"
        "      repositories.\n"
        "    - **AI Analysis**: Ask questions about stored evaluation results in natural language. The assistant\n"
        "      answers by querying the triplestore with SPARQL.\n"
    )
features += (
    "    - **Service Status**: Traffic-light status of the three external evaluation services, checked automatically on the server.\n"
    "    - **GitHub Repository**: Access the source code and documentation.\n"
)
st.markdown(features)

st.subheader("How the scores are computed")
st.write(
    "Each tool tests a set of metrics, and every metric result is stored as a quality measurement with a "
    "score between 0 and 1. The metrics are assigned to the four FAIR dimensions "
    "(Findability, Accessibility, Interoperability, Reusability) in the FAIRagro metric vocabulary, "
    "and the dimension score is the average of its metric scores. A test that is only partly met counts as 0.5. "
    "All scores in the app use this 0–1 scale; counts of passed tests are always shown as counts, "
    "never as percentages.\n\n"
    "Two rules shape the averages: F-UJI checks several metrics with more than one sub-test, and these "
    "sub-tests are averaged into one result per metric. FAIR Champion's tests are designed for datasets, "
    "so for a DOI registered as another publication type (e.g. a journal article or report) its results "
    "are shown but left out of the averages; DOIs without a known type count as datasets.\n\n"
    "Because the tools use different metrics, their results are primarily meant to be compared side by side. "
    "The overall scores are a rough orientation: for a single publication, the overall score is the mean of "
    "the service scores (each service counts equally, however many tests it runs); for an RDI, it is the "
    "average of these overall scores over all its publications."
)

# ── Services and their metrics in detail ──────────────────────────────────────
# Streamlit does not allow nested expanders, so the per-dimension accordions
# are rendered as HTML <details> blocks inside each service expander.
st.markdown(
    """
    <style>
    .fair-dim { margin-bottom: 0.9em; border: 1px solid rgba(49, 53, 57, 0.2); border-radius: 6px; }
    .fair-dim > summary { font-weight: 600; cursor: pointer; padding: 8px 12px; }
    .fair-dim[open] > summary { border-bottom: 1px solid rgba(49, 53, 57, 0.2); }
    .fair-dim > p.dim-def { color: gray; font-style: italic; margin: 8px 12px 0 12px; }
    .fair-dim > p.dim-note { color: gray; margin: 8px 12px; }
    .fair-dim table { border-collapse: collapse; width: 100%; margin: 10px 12px 12px 12px; }
    .fair-dim th, .fair-dim td {
        border: 1px solid rgba(49, 53, 57, 0.2);
        padding: 6px 10px;
        text-align: left;
        vertical-align: top;
    }
    .fair-dim th { background: rgba(49, 53, 57, 0.06); }
    .fair-dim tr.principle td { background: rgba(49, 53, 57, 0.03); }
    .fair-dim small { color: gray; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.subheader("The evaluation services in detail")
st.caption(
    "Expand a service to see its metrics grouped by FAIR dimension; each dimension is a collapsible "
    "section listing, per principle, every individual test and what exactly is checked. Names, codes "
    "and definitions come from the FAIRagro metric vocabulary (the same vocabulary the evaluation "
    "results are built from)."
)


def _fc_bare_code(code: str) -> str:
    match = re.search(r"\(([FAIR]\d(?:\.\d)?[A-B]?)\)\s*$", code)
    if match:
        return match.group(1)
    match = re.search(r"([FAIR]\d(?:\.\d)?[A-B]?)$", code)
    return match.group(1) if match else code


def _metric_cell_html(style: str, m: dict) -> str:
    if style == "fuji":
        # F-UJI sub-tests are known by their code, e.g. FsF-F1-01MD-1
        return f"<code>{escape(m['code'])}</code>"
    if style == "fc":
        return f"<b>{escape(m['name'])}</b><br><small>{escape(_fc_bare_code(m['code']))}</small>"
    return f"<b>{escape(m['name'])}</b><br><small>{escape(m['code'])}</small>"


def _table_html(style: str, principles: list) -> str:
    rows = ["<tr><th>Principle</th><th>Metric</th><th>What the test checks</th></tr>"]
    for p in principles:
        head = f"{p['code']} – {p['name']}" if p["name"] else p["code"]
        rows.append(f'<tr class="principle"><td colspan="3"><b>{escape(head)}</b></td></tr>')
        for m in p["metrics"]:
            rows.append(
                f"<tr><td></td><td>{_metric_cell_html(style, m)}</td>"
                f"<td>{escape(m['definition'])}</td></tr>"
            )
    return "<table>" + "".join(rows) + "</table>"


def _dim_count(dim: dict) -> int:
    return sum(len(p["metrics"]) for p in dim["principles"])


# F-UJI sub-test IRIs end in a test number, e.g. FsF-LicenseInformationMetric-1
# and -2 are two sub-tests of one metric. The results page averages them per
# metric in the same way (overview_builder), so both pages give the same count.
_FUJI_SUBTEST = re.compile(r"-\d+[a-c]?$")


def _fuji_metric_count(dims) -> int:
    return len({
        _FUJI_SUBTEST.sub("", str(m["uri"]).rsplit("#", 1)[-1])
        for d in dims for p in d["principles"] for m in p["metrics"]
    })


def _dim_details_html(style: str, dim: dict, show_definition: bool = True) -> str:
    count = _dim_count(dim)
    definition = f'<p class="dim-def">{escape(dim["definition"])}</p>' if show_definition else ""
    unit = "sub-tests" if style == "fuji" else "metrics"
    return (
        f'<details class="fair-dim"><summary>{escape(dim["name"])} – {count} {unit}</summary>'
        f"{definition}{_table_html(style, dim['principles'])}</details>"
    )


for svc in build_catalog():
    count = sum(_dim_count(d) for d in svc["dimensions"].values())
    if svc["style"] == "fuji":
        # The results group F-UJI sub-tests per metric, so name both counts.
        label = f"{svc['name']} – {_fuji_metric_count(svc['dimensions'].values())} metrics ({count} sub-tests)"
    else:
        label = f"{svc['name']} – {count} metrics"
    with st.expander(label):
        st.markdown(svc["intro"])
        html = [
            _dim_details_html(svc["style"], dim)
            for dim in svc["dimensions"].values()
        ]
        if svc["legacy"]:
            legacy_count = sum(_dim_count(d) for d in svc["legacy"]["dimensions"].values())
            legacy_dims = "".join(
                f'<details class="fair-dim"><summary>{escape(dim["name"])} – '
                f'{_dim_count(dim)} sub-tests</summary>'
                f'{_table_html(svc["style"], dim["principles"])}</details>'
                for dim in svc["legacy"]["dimensions"].values()
            )
            html.append(
                f'<details class="fair-dim"><summary>{escape(svc["legacy"]["title"])}</summary>'
                f'<p class="dim-note">{escape(svc["legacy"]["note"])}</p>'
                f'<p class="dim-note">Dimension definitions are the same as in the current '
                f"metric set above.</p>"
                f"{legacy_dims}</details>"
            )
        st.markdown("".join(html), unsafe_allow_html=True)

st.subheader("Links to share")
st.markdown(
    "Views can be shared as links: on RDI Details and Browse Publications the address in the browser "
    "follows the current selection, and other sites can send DOIs straight to the evaluation. "
    "Examples:\n\n"
    "- `rdi_evaluation?rdi=BonaRes&tab=Metrics` – the metrics of one RDI\n"
    "- `browse_publications?rdis=OpenAgrar&q=soil` – a filtered list of publications\n"
    "- `fair_evaluation?doi=10.5447/ipk/2020/31` – a DOI prefilled for evaluation "
    "(add `&show=stored` to show its latest stored results)"
)

st.subheader("Source code and project")
st.write(
    "FAIR-ER is open source: see the [GitHub repository](https://github.com/fairagro/fair-er) for the code, "
    "documentation and issue tracker. It is developed in [FAIRagro](https://fairagro.net), the NFDI "
    "consortium for agrosystem research."
)

# Footer
st.markdown("---")
