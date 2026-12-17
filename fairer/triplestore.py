"""OxyGraph triplestore client (replaces Apache Jena Fuseki).

OxyGraph serves one SPARQL endpoint per server. The logical "datasets"
used across the app are mapped to named graphs inside that single store:

    "demo"  ->  GRAPH <https://fairagro.net/triplestore#demo>

OxyGraph endpoints (default port 7878):
    POST /query    SPARQL query   (SPARQL 1.1 Protocol)
    POST /update   SPARQL update  (SPARQL 1.1 Protocol)
    GET|PUT|POST|DELETE /store?graph=...  SPARQL 1.1 Graph Store Protocol
"""

import os
import re

import requests
from dotenv import load_dotenv

from fairer.config import testing

load_dotenv()

# Inside the docker network the store is reachable as "oxigraph";
# for local development (config.testing) OXIGRAPH_LOCAL takes precedence.
if testing:
    OXIGRAPH_URL = os.environ.get("OXIGRAPH_LOCAL", "http://127.0.0.1:7878")
else:
    OXIGRAPH_URL = os.environ.get("OXIGRAPH_URL", "http://127.0.0.1:7878")
OXIGRAPH_URL = OXIGRAPH_URL.rstrip("/")

GRAPH_NS = "https://fairagro.net/triplestore#"

# Catalog graph holding the FAIR metric/dimension definitions. Every query
# automatically gets it as a named graph (FROM NAMED) so that dataset
# queries can join metric metadata via GRAPH <...>.
FAIR_METRICS_DATASET = "FAIR_Metrics"
FAIR_METRICS_GRAPH = GRAPH_NS + FAIR_METRICS_DATASET

# Logical dataset name for "all RDI datasets at once" (display names live
# in rdi_scores.RDI_DATASETS).
ALL_DATASETS = "ALL"
RDI_DATASETS = ["e!DAL", "bonares", "openagrar", "nsfi", "publisso"]


def graph_iri(dataset: str) -> str:
    """Named graph that holds the logical dataset."""
    return f"{GRAPH_NS}{dataset}"


_HAS_DATASET_CLAUSE = re.compile(r"\bFROM\s+(?:NAMED\s+)?[<>]", re.IGNORECASE)
_LEADING_QUERY = re.compile(
    r"^\s*(?:PREFIX\s+\S+\s*<[^>]*>\s*|BASE\s*<[^>]*>\s*|#[^\n]*\n|\s)*(SELECT|ASK|CONSTRUCT)\b",
    re.IGNORECASE,
)
_FIRST_WHERE = re.compile(r"\b(WHERE|VALUES)\b", re.IGNORECASE)


def inject_graph(query: str, dataset: str) -> str:
    """Restrict a SELECT/ASK/CONSTRUCT query to the dataset's named graph.

    OxyGraph only evaluates queries against the default graph unless a
    dataset clause is given. Per SPARQL grammar, 'FROM <graph>' belongs
    between the query clause and WHERE. The FAIR_Metrics catalog graph is
    added as 'FROM NAMED' so queries can join metric metadata with
    GRAPH <FAIR_METRICS_GRAPH>. Queries that already contain a FROM
    clause, or that are not plain queries, are returned unchanged.

    dataset == ALL_DATASETS spans every RDI graph at once.
    """
    if _HAS_DATASET_CLAUSE.search(query):
        return query
    if not _LEADING_QUERY.match(query):
        return query
    match = _FIRST_WHERE.search(query)
    if not match:
        return query
    if dataset == ALL_DATASETS:
        graphs = " ".join(f"FROM <{graph_iri(name)}>" for name in RDI_DATASETS)
        clause = f"{graphs} FROM NAMED <{FAIR_METRICS_GRAPH}> "
    else:
        clause = f"FROM <{graph_iri(dataset)}> FROM NAMED <{FAIR_METRICS_GRAPH}> "
    return query[: match.start()] + clause + query[match.start():]


def sparql_query(dataset: str, query: str, timeout: int = 30) -> dict:
    """Run a SPARQL query against a logical dataset, return JSON results.

    Raises requests.HTTPError (with the server error body) on non-2xx.
    """
    response = requests.post(
        f"{OXIGRAPH_URL}/query",
        data={"query": inject_graph(query, dataset)},
        headers={"Accept": "application/sparql-results+json"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def upload_graph(dataset: str, data, content_type: str = "text/turtle", timeout: int = 30) -> None:
    """Upload RDF data into a logical dataset (its named graph)."""
    requests.post(
        f"{OXIGRAPH_URL}/store",
        params={"graph": graph_iri(dataset)},
        data=data,
        headers={"Content-Type": content_type},
        timeout=timeout,
    ).raise_for_status()


def download_graph(dataset: str, accept: str = "application/n-triples", timeout: int = 300) -> bytes | None:
    """Export a logical dataset's named graph (Graph Store GET).

    Returns the serialized bytes, or None when the graph does not exist."""
    response = requests.get(
        f"{OXIGRAPH_URL}/store",
        params={"graph": graph_iri(dataset)},
        headers={"Accept": accept},
        timeout=timeout,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


def replace_graph(dataset: str, data, content_type: str = "application/n-triples", timeout: int = 300) -> None:
    """Replace a logical dataset's named graph with `data` (Graph Store PUT)."""
    requests.put(
        f"{OXIGRAPH_URL}/store",
        params={"graph": graph_iri(dataset)},
        data=data,
        headers={"Content-Type": content_type},
        timeout=timeout,
    ).raise_for_status()


def clear_graph(dataset: str, timeout: int = 30) -> None:
    """Remove all data from a logical dataset. A missing graph is a no-op.

    Uses the Graph Store Protocol (DELETE /store?graph=). SPARQL Update
    (POST /update) only addresses OxyGraph's default graph, so dataset
    management must go through the store endpoint.
    """
    response = requests.delete(
        f"{OXIGRAPH_URL}/store",
        params={"graph": graph_iri(dataset)},
        timeout=timeout,
    )
    if response.status_code not in (200, 201, 204, 404):
        response.raise_for_status()


def list_graphs() -> list[str]:
    """Names of the logical datasets that currently contain data."""
    response = requests.post(
        f"{OXIGRAPH_URL}/query",
        data={"query": "SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }"},
        headers={"Accept": "application/sparql-results+json"},
        timeout=30,
    )
    response.raise_for_status()
    names = [
        binding["g"]["value"][len(GRAPH_NS):]
        for binding in response.json()["results"]["bindings"]
        if binding["g"]["value"].startswith(GRAPH_NS)
    ]
    return sorted(names)


def ping(timeout: int = 5) -> bool:
    """True if the triplestore is reachable and answering queries."""
    try:
        response = requests.post(
            f"{OXIGRAPH_URL}/query",
            data={"query": "ASK { ?s ?p ?o }"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=timeout,
        )
        return response.status_code == 200
    except requests.RequestException:
        return False
