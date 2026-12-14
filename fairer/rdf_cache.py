from rdflib import Graph, Namespace
from rdflib.namespace import RDF

# Define namespaces
FAIRAGRO = Namespace("https://fairagro.net/ontology#")
DQV = Namespace("http://www.w3.org/ns/dqv#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")

# Path to the metrics TTL file
METRICS_TTL_PATH = "catalog/FAIR_data_quality_metrics.ttl"

# Load the static metrics graph only once
metrics_graph = Graph()
metrics_graph.parse(METRICS_TTL_PATH, format="ttl")

# FAIR principle code -> skos:prefLabel, from the catalog's principle nodes.
PRINCIPLE_NAMES: dict[str, str] = {}
for concept, _, _ in metrics_graph.triples((None, RDF.type, SKOS.Concept)):
    notation = metrics_graph.value(concept, SKOS.notation)
    pref = metrics_graph.value(concept, SKOS.prefLabel)
    if notation is not None and pref is not None:
        PRINCIPLE_NAMES[str(notation)] = str(pref)

# Full metric IRI -> FAIR principle code, from the catalog's
# fairagro:testsPrinciple mapping (local fallback for the store-derived
# values in rdi_insights).
PRINCIPLE_CODE_BY_METRIC: dict[str, str] = {}
for metric, _, concept in metrics_graph.triples((None, FAIRAGRO.testsPrinciple, None)):
    notation = metrics_graph.value(concept, SKOS.notation)
    if notation is not None:
        PRINCIPLE_CODE_BY_METRIC[str(metric)] = str(notation)

# Export only what needs to be used in other modules
__all__ = [
    "FAIRAGRO",
    "DQV",
    "SKOS",
    "metrics_graph",
    "PRINCIPLE_NAMES",
    "PRINCIPLE_CODE_BY_METRIC",
]
