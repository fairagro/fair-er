"""Look up evaluation results that are already in the triplestore.

Used by the "Evaluate a Publication" page: before a DOI is evaluated live,
the page checks whether the store already holds a run for it and offers to
show that run instead. Read-only – nothing is written to the store.

Every run is a dqv:QualityMetadata container attached to the dataset node
<https://doi.org/DOI> (see doi_to_dqv.py). load_run() rebuilds the same
graph shape that create_dqv_representation() produces for a single run, so
the page can render it like a fresh evaluation.
"""
from __future__ import annotations

import requests
from rdflib import Graph

from fairer.triplestore import FAIR_METRICS_GRAPH, OXIGRAPH_URL

_PREFIXES = """PREFIX dqv: <http://www.w3.org/ns/dqv#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX dcat: <http://www.w3.org/ns/dcat#>
PREFIX dcterms: <http://purl.org/dc/terms/>
"""

SERVICE_LABELS = {
    "https://fairagro.net/ontology#FAIRChampion": "FAIR Champion",
    "https://fairagro.net/ontology#FUJIAutomatedFAIRDataAssessmentTool": "F-UJI",
    "https://fairagro.net/ontology#FAIRChecker": "FAIR-Checker",
}


def _iri(value: str) -> str:
    """Return value as a SPARQL IRI, refusing characters that would break it."""
    if any(ch in value for ch in '<>"{}|\\^` \n\r\t'):
        raise ValueError(f"not usable as IRI: {value!r}")
    return f"<{value}>"


def _post(query: str, accept: str, timeout: int) -> requests.Response:
    response = requests.post(
        f"{OXIGRAPH_URL}/query",
        data={"query": query},
        headers={"Accept": accept},
        timeout=timeout,
    )
    response.raise_for_status()
    return response


def find_latest_runs(dois: list[str], timeout: int = 15) -> dict[str, dict]:
    """Latest stored run per DOI.

    Returns {doi: {"graph": named graph, "qm": run IRI, "start": ISO time,
    "services": [display names]}} for the DOIs that have a stored run.
    Any store problem yields {} so the page simply evaluates live.
    """
    # DOIs are case-insensitive, stored IRIs keep the registrant's spelling:
    # compare lower-cased.
    values = []
    for doi in dois:
        try:
            _iri(f"https://doi.org/{doi}")
        except ValueError:
            continue
        values.append('"' + f"https://doi.org/{doi}".lower() + '"')
    if not values:
        return {}
    query = _PREFIXES + f"""
SELECT ?doi ?g ?qm ?start (GROUP_CONCAT(DISTINCT STR(?svc); separator=" ") AS ?services)
WHERE {{
  GRAPH ?g {{
    ?doi dqv:hasQualityMetadata ?qm .
    FILTER(LCASE(STR(?doi)) IN ({', '.join(values)}))
    ?qm prov:wasGeneratedBy ?act .
    ?act prov:startedAtTime ?start .
    OPTIONAL {{ ?qm dqv:hasQualityMeasurement ?m . ?m prov:wasAttributedTo ?svc }}
  }}
  FILTER(?g != <{FAIR_METRICS_GRAPH}>)
}}
GROUP BY ?doi ?g ?qm ?start
ORDER BY ?doi DESC(?start)"""
    try:
        rows = _post(query, "application/sparql-results+json", timeout).json()["results"]["bindings"]
    except (requests.RequestException, ValueError, KeyError):
        return {}

    latest: dict[str, dict] = {}
    for row in rows:
        doi = row["doi"]["value"].removeprefix("https://doi.org/").lower()
        if doi in latest:  # rows are sorted newest first per DOI
            continue
        services = [
            SERVICE_LABELS.get(iri, iri.rsplit("#", 1)[-1])
            for iri in row.get("services", {}).get("value", "").split()
        ]
        latest[doi] = {
            "dataset": row["doi"]["value"],
            "graph": row["g"]["value"],
            "qm": row["qm"]["value"],
            "start": row["start"]["value"],
            "services": sorted(services),
        }
    # Map back to the DOI spelling the visitor entered (DOIs are case-insensitive).
    by_lower = {doi.lower(): doi for doi in dois}
    return {by_lower[doi]: run for doi, run in latest.items() if doi in by_lower}


def load_run(doi: str, run: dict, timeout: int = 30) -> Graph | None:
    """The stored run as a graph shaped like a fresh single-run evaluation."""
    try:
        dataset = _iri(run["dataset"])
        qm = _iri(run["qm"])
        graph = _iri(run["graph"])
    except ValueError:
        return None
    query = _PREFIXES + f"""
CONSTRUCT {{ ?s ?p ?o }}
WHERE {{
  GRAPH {graph} {{
    {{ BIND({dataset} AS ?s) ?s ?p ?o
       FILTER(?p != dqv:hasQualityMetadata || ?o = {qm}) }}
    UNION {{ {dataset} dcat:distribution ?s . ?s ?p ?o }}
    UNION {{ {dataset} dcterms:publisher ?s . ?s ?p ?o }}
    UNION {{ BIND({qm} AS ?s) ?s ?p ?o }}
    UNION {{ {qm} prov:wasGeneratedBy ?s . ?s ?p ?o }}
    UNION {{ {qm} dqv:hasQualityMeasurement ?s . ?s ?p ?o }}
  }}
}}"""
    try:
        data = _post(query, "application/n-triples", timeout).text
    except requests.RequestException:
        return None
    result = Graph()
    result.parse(data=data, format="nt")
    return result if len(result) else None
