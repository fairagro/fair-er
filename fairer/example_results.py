"""Stored example results for the example DOIs.

Each file in ``example_results/`` is a complete DQV evaluation graph
(FAIR Champion + F-UJI + FC) that the app produced for that DOI. The "See an
example" buttons in ``app_pages/fair_evaluation.py`` load them
instead of calling the external services, so the examples work without any
network traffic.

Filename convention: the DOI with ``/`` replaced by ``_``, e.g.
``10.4228/d7y2-tw27`` -> ``example_results/10.4228_d7y2-tw27.ttl``.
"""

from pathlib import Path

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, PROV

FAIRAGRO = Namespace("https://fairagro.net/ontology#")
DQV = Namespace("http://www.w3.org/ns/dqv#")

# label -> DOI (shown on the "See an example" buttons); each DOI has a cached graph.
EXAMPLE_DOIS = {
    "BonaRes (ZALF)": "10.4228/d7y2-tw27",
    "OpenAgrar (JKI)": "10.2905/d6ef74c6-ba91-4e37-827e-d0854fbe85dd",
    "e!DAL (IPK)": "10.5447/ipk/2020/31",
}

_SERVICE_TO_TOOL = {
    "champion": FAIRAGRO["FAIRChampion"],
    "fuji": FAIRAGRO["FUJIAutomatedFAIRDataAssessmentTool"],
    "fc": FAIRAGRO["FAIRChecker"],
}

_DIR = Path(__file__).parent.parent / "example_results"


def load_example_graph(
    doi: str,
    include_champion: bool = True,
    include_fuji: bool = True,
    include_fc: bool = True,
):
    """Return the cached DQV graph for a DOI, restricted to the selected
    services. Returns None if the DOI has no cached example results."""
    path = _DIR / (doi.replace("/", "_") + ".ttl")
    if not path.exists():
        return None

    graph = Graph()
    graph.parse(str(path), format="turtle")

    keep_tools = {
        tool
        for service, tool in _SERVICE_TO_TOOL.items()
        if (service == "champion" and include_champion)
        or (service == "fuji" and include_fuji)
        or (service == "fc" and include_fc)
    }
    if len(keep_tools) == len(_SERVICE_TO_TOOL):
        return graph

    # Only measurements of excluded services are dropped; the run container
    # is attributed to every service that ran and must survive.
    drop = {
        subject
        for subject, predicate, obj in graph
        if predicate == PROV.wasAttributedTo
        and graph.value(subject, RDF.type) == DQV.QualityMeasurement
        and obj not in keep_tools
    }

    # Attribution/association of the run container and activity to excluded
    # services (measurement-level attribution goes with the dropped rows).
    for subject, predicate, obj in list(graph):
        if (
            predicate in (PROV.wasAttributedTo, PROV.wasAssociatedWith)
            and obj not in keep_tools
        ):
            graph.remove((subject, predicate, obj))

    if not drop:
        return graph

    for container, predicate, measurement in list(graph):
        if predicate == DQV.hasQualityMeasurement and measurement in drop:
            graph.remove((container, predicate, measurement))

    filtered = Graph()
    for subject, predicate, obj in graph:
        if subject not in drop:
            filtered.add((subject, predicate, obj))
    return filtered
