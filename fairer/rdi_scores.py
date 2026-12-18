"""Live FAIR dimension scores per RDI, computed against the OxyGraph store.

Scores are cached in a JSON file and only recalculated when the triple
count of a dataset (or of the FAIR_Metrics vocabulary) changes.
"""

import json
import pathlib
from datetime import datetime

from fairer import triplestore as ts
from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER
from fairer.object_types import (DATASET_ONLY_METRIC_PREFIXES, sparql_applicability_filter,
                                 sparql_is_publication)

CACHE_FILE = pathlib.Path(__file__).parent / ".rdi_cache.json"

# Display name -> logical dataset (named graph) in the store.
# None = dataset not in the store yet.
RDI_DATASETS = {
    "e!DAL-PGP (IPK)": "e!DAL",
    "BonaRes (ZALF)": "bonares",
    "OpenAgrar (JKI)": "openagrar",
    "National Soil & Forest Inventories (Thünen)": "nsfi",
    "PUBLISSO Repository for Life Sciences (ZB MED)": "publisso",
    "PhenoRob DB (UBN)": None,
    "PlabiPD (FZJ)": None,
    "Edaphobase (SGN)": None,
    "GBIS/I, LIMS (IPK)": None,
    "JKI-DataCube (JKI)": None,
    "SRADI (TUM)": None,
    "BonaRes Knowledge Library (UFZ)": None,
    "Open Data Server (DWD)": None,
}


# Short names for buttons and pickers; tables and charts keep the full name.
_RDI_SHORT_NAMES = {
    "National Soil & Forest Inventories (Thünen)": "Thünen",
    "PUBLISSO Repository for Life Sciences (ZB MED)": "PUBLISSO",
    "BonaRes Knowledge Library (UFZ)": "BonaRes KL",
    "Open Data Server (DWD)": "DWD",
}


def rdi_short_name(display_name: str) -> str:
    """Short RDI name: an explicit short form, else the part before " ("."""
    return _RDI_SHORT_NAMES.get(display_name) or display_name.partition(" (")[0]

DIMENSIONS = ["Findability", "Accessibility", "Interoperability", "Reusability"]

# Average dimension scores over every measurement of a dataset.
#
# Runs: every evaluation run is a dqv:QualityMetadata container
# (dqv:hasQualityMeasurement -> measurements, prov:wasGeneratedBy ->
# activity with prov:startedAtTime). The store accumulates one container
# per run per DOI, so for each (DOI, metric) only the value from the run
# with MAX(prov:startedAtTime) counts. Patterns that share a subject are
# semicolon-joined (OxyGraph returns no rows for two separate triple
# patterns on the same subject).
#
# _LATEST_RUN is the final-form (single braces) latest-run subquery, shared
# with rdi_insights; it is substituted via .format(), whose substitution
# values are not re-formatted, so its braces pass through unchanged.
_LATEST_RUN = """{
    SELECT ?doi ?metric (MAX(?start) AS ?maxStart) WHERE {
      ?qm dqv:hasQualityMeasurement ?m ;
          prov:wasGeneratedBy ?act .
      ?act prov:startedAtTime ?start .
      ?m dqv:isMeasurementOf ?metric ;
         dqv:computedOn ?doi .
    } GROUP BY ?doi ?metric
}"""

_SCORE_QUERY = """PREFIX dqv: <http://www.w3.org/ns/dqv#>
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?dim (AVG(?v) AS ?avg) (COUNT(?v) AS ?n) WHERE {{
  {latest_run}
  ?m dqv:isMeasurementOf ?metric ;
     dqv:value ?v ;
     dqv:computedOn ?doi .
  ?qm dqv:hasQualityMeasurement ?m ;
      prov:wasGeneratedBy ?act2 .
  ?act2 prov:startedAtTime ?start2 .
  FILTER(?start2 = ?maxStart)
  {applicability}
  GRAPH <{metrics}> {{ ?metric dqv:inDimension ?dim }}
}} GROUP BY ?dim"""

# Services whose metric IRIs start with these prefixes (for coverage counts).
_SERVICE_PREFIXES = {
    FAIR_CHAMPION: "https://fairagro.net/ontology#Champion-",
    F_UJI: "https://fairagro.net/ontology#FsF-",
    FAIR_CHECKER: "https://fairagro.net/ontology#FC-",
}

# Publications with at least one result per service.
_COVERAGE_QUERY = """PREFIX dqv: <http://www.w3.org/ns/dqv#>
SELECT ?svc (COUNT(DISTINCT ?doi) AS ?c) WHERE {{
  ?m dqv:isMeasurementOf ?metric ;
     dqv:computedOn ?doi .
  VALUES (?svc ?prefix) {{ {values} }}
  FILTER(STRSTARTS(STR(?metric), ?prefix))
}} GROUP BY ?svc"""

# Evaluated publications registered as a clear publication type (article, book, ...).
_NON_DATASET_QUERY = """PREFIX dcat: <http://www.w3.org/ns/dcat#>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX dqv: <http://www.w3.org/ns/dqv#>
SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {{
  ?d a dcat:Dataset ;
     dcterms:type ?t ;
     dqv:hasQualityMetadata ?qm .
  FILTER({is_publication})
}}"""


# Publications (DOIs) in a dataset that have at least one evaluation run.
_DATASET_COUNT_QUERY = """PREFIX dcat: <http://www.w3.org/ns/dcat#>
PREFIX dqv: <http://www.w3.org/ns/dqv#>
SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {
  ?d a dcat:Dataset ;
     dqv:hasQualityMetadata ?qm .
}"""


def _count_datasets(dataset: str) -> int:
    binding = ts.sparql_query(dataset, _DATASET_COUNT_QUERY)["results"]["bindings"][0]
    return int(binding["c"]["value"])


def _count_graph(dataset: str) -> int:
    binding = ts.sparql_query(
        dataset, "SELECT (COUNT(*) AS ?c) WHERE { ?s ?p ?o }"
    )["results"]["bindings"][0]
    return int(binding["c"]["value"])


def _service_coverage(dataset: str) -> dict:
    values = " ".join(f'("{name}" "{prefix}")' for name, prefix in _SERVICE_PREFIXES.items())
    rows = ts.sparql_query(dataset, _COVERAGE_QUERY.format(values=values))["results"]["bindings"]
    found = {b["svc"]["value"]: int(b["c"]["value"]) for b in rows}
    return {name: found.get(name, 0) for name in _SERVICE_PREFIXES}


def _count_non_datasets(dataset: str) -> int:
    query = _NON_DATASET_QUERY.format(is_publication=sparql_is_publication("?t"))
    binding = ts.sparql_query(dataset, query)["results"]["bindings"][0]
    return int(binding["c"]["value"])


# How the overall score is computed; part of the cache key, so a changed rule
# recomputes cached entries.
OVERALL_RULE = "mean of publications, each the mean of its services"


def overall_score(dataset: str) -> float | None:
    """The overall score of an RDI, as on the other pages.

    Per publication the mean of its service scores (each service counts
    equally, however many tests it runs), then the mean over all
    publications. This is the "Overall" of a single evaluation and of the
    Browse Publications list, averaged over the RDI.
    """
    from fairer import rdi_insights  # local import: rdi_insights imports this module

    matrix, _ = rdi_insights.get_matrix(dataset)
    # Only the three current services (legacy rows keep their own names).
    matrix = matrix[matrix["service"].isin(set(rdi_insights.SERVICE_NAMES.values()))]
    if matrix.empty:
        return None
    per_service = matrix.groupby(["doi", "service"])["value"].mean()
    return float(per_service.groupby("doi").mean().mean())


def score_dataset(dataset: str) -> dict:
    """Average dimension scores over every measurement of a dataset.

    Results of dataset-only services on objects registered as another type
    are left out (fairer/object_types.py).
    """
    rows = ts.sparql_query(
        dataset,
        _SCORE_QUERY.format(
            latest_run=_LATEST_RUN,
            metrics=ts.FAIR_METRICS_GRAPH,
            applicability=sparql_applicability_filter(),
        ),
        timeout=300,
    )["results"]["bindings"]
    dim_scores = {}
    total = 0
    for binding in rows:
        dimension = binding["dim"]["value"].rsplit("#", 1)[-1].capitalize()
        if dimension not in DIMENSIONS:
            continue
        avg = float(binding["avg"]["value"])
        count = int(binding["n"]["value"])
        dim_scores[dimension] = avg
        total += count
    for dimension in DIMENSIONS:
        dim_scores.setdefault(dimension, 0.0)
    overall = overall_score(dataset)
    return {
        "dimension_scores": dim_scores,
        "overall": overall if overall is not None else 0.0,
        "overall_rule": OVERALL_RULE,
        "measurement_count": total,
        "dataset_count": _count_datasets(dataset),
        "service_coverage": _service_coverage(dataset),
        "non_dataset_count": _count_non_datasets(dataset),
        "rules": list(DATASET_ONLY_METRIC_PREFIXES),
    }


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {"metrics_triples": None, "datasets": {}}


def _save_cache(cache: dict) -> None:
    CACHE_FILE.write_text(json.dumps(cache, indent=1))


def get_rdi_scores(force: bool = False) -> dict:
    """Score for every configured RDI, keyed by display name.

    Entries have a "status": "no_data" (graph not in store),
    "cache" (served from cache, counts unchanged) or "computed"
    (recalculated in this call).
    """
    cache = {"metrics_triples": None, "datasets": {}} if force else _load_cache()
    store_graphs = set(ts.list_graphs())
    metrics_triples = (
        _count_graph(ts.FAIR_METRICS_DATASET) if ts.FAIR_METRICS_DATASET in store_graphs else 0
    )

    result = {}
    for display_name, dataset in RDI_DATASETS.items():
        if dataset is None or dataset not in store_graphs:
            result[display_name] = {"status": "no_data"}
            continue
        triples = _count_graph(dataset)
        entry = cache["datasets"].get(dataset)
        fresh = (
            not force
            and entry is not None
            and entry.get("triples") == triples
            and "dataset_count" in entry  # entries cached before the count existed
            and entry.get("overall_rule") == OVERALL_RULE
            # a changed dataset-only rule changes the averages
            and entry.get("rules") == list(DATASET_ONLY_METRIC_PREFIXES)
            and cache.get("metrics_triples") == metrics_triples
        )
        if fresh:
            entry["status"] = "cache"
            result[display_name] = entry
            continue
        scores = score_dataset(dataset)
        entry = {
            "status": "computed",
            **scores,
            "triples": triples,
            "computed_at": datetime.now().isoformat(timespec="seconds"),
        }
        cache["datasets"][dataset] = entry
        result[display_name] = entry

    cache["metrics_triples"] = metrics_triples
    _save_cache(cache)
    return result


def clear_cache() -> None:
    if CACHE_FILE.exists():
        CACHE_FILE.unlink()
