"""Deeper per-RDI insights: metric-level table, principle grouping,
and FAIR-Checker / FAIR Champion / FUJI agreement analysis.

The per-DOI measurement matrix is fetched once per dataset (a few
seconds for large stores) and cached as pickle, invalidated by the
same triple counts as the dimension score cache.
"""

import pathlib
import pickle

import pandas as pd

from fairer import rdi_scores
from fairer import triplestore as ts
from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER, SERVICES
from fairer.object_types import DATASET_ONLY_METRIC_PREFIXES, sparql_applicability_filter
from fairer.rdf_cache import FAIRAGRO, PRINCIPLE_CODE_BY_METRIC, PRINCIPLE_NAMES

CACHE_FILE = pathlib.Path(__file__).parent / ".rdi_insights_cache.pkl"

# Display names keyed by the (unchanged) service IRIs; unknown services
# (e.g. legacy rows) fall back to the local name of their IRI.
SERVICE_NAMES = {
    str(FAIRAGRO["FAIRChecker"]): FAIR_CHECKER,
    str(FAIRAGRO["FAIRChampion"]): FAIR_CHAMPION,
    str(FAIRAGRO["FUJIAutomatedFAIRDataAssessmentTool"]): F_UJI,
}

# Metric metadata, including the principle code and name: a one-hop
# fairagro:testsPrinciple join in the catalog (the principle nodes carry
# skos:notation and skos:prefLabel).
_METRIC_QUERY = """PREFIX dqv: <http://www.w3.org/ns/dqv#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX fairagro: <https://fairagro.net/ontology#>
SELECT ?metric ?label ?dim ?code ?pname WHERE {
  ?metric a dqv:Metric .
  OPTIONAL { ?metric skos:prefLabel ?label }
  OPTIONAL { ?metric dqv:inDimension ?dim }
  OPTIONAL {
    ?metric fairagro:testsPrinciple ?p .
    ?p skos:notation ?code .
    ?p skos:prefLabel ?pname .
  }
}"""

# Per-DOI measurement matrix. The DOI is read from dqv:computedOn (the
# dataset IRI, = the DOI); the service from prov:wasAttributedTo. As in
# rdi_scores, only the latest run per (DOI, metric) counts, and results of
# dataset-only services on non-dataset objects are left out.
_DOI_MATRIX_QUERY = f"""PREFIX dqv: <http://www.w3.org/ns/dqv#>
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?doi ?svc ?metric ?v WHERE {{
  {rdi_scores._LATEST_RUN}
  ?m dqv:isMeasurementOf ?metric ;
     dqv:value ?v ;
     dqv:computedOn ?doi ;
     prov:wasAttributedTo ?svc .
  ?qm dqv:hasQualityMeasurement ?m ;
      prov:wasGeneratedBy ?act2 .
  ?act2 prov:startedAtTime ?start2 .
  FILTER(?start2 = ?maxStart)
  {sparql_applicability_filter()}
}}"""


def _local(iri: str) -> str:
    return iri.rsplit("#", 1)[-1]


def _service_display(iri: str) -> str:
    return SERVICE_NAMES.get(iri, _local(iri))


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return pickle.loads(CACHE_FILE.read_bytes())
        except (pickle.PickleError, OSError, EOFError):
            pass
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_FILE.write_bytes(pickle.dumps(cache))


def clear_cache() -> None:
    if CACHE_FILE.exists():
        CACHE_FILE.unlink()


def _matrix(dataset: str) -> pd.DataFrame:
    rows = ts.sparql_query(dataset, _DOI_MATRIX_QUERY, timeout=600)["results"]["bindings"]
    return pd.DataFrame(
        [
            {
                "doi": b["doi"]["value"].removeprefix("https://doi.org/"),
                "service": _service_display(b["svc"]["value"]),
                "metric": _local(b["metric"]["value"]),
                "value": float(b["v"]["value"]),
            }
            for b in rows
        ],
        columns=["doi", "service", "metric", "value"],
    )


def get_matrix(dataset: str, force: bool = False) -> tuple[pd.DataFrame, dict]:
    """Per-DOI measurement matrix plus metric metadata (label, dimension, principle).

    Returns (matrix, metric_info). Cached, invalidated by triple counts.
    """
    cache = {} if force else _load_cache()
    triples = rdi_scores._count_graph(dataset)
    entry = cache.get(dataset)
    # The cached matrix carries service display names: a renamed service
    # invalidates it like a changed triple count.
    if (entry is not None and entry["triples"] == triples and entry.get("services") == SERVICES
            and entry.get("rules") == DATASET_ONLY_METRIC_PREFIXES):
        return entry["matrix"], entry["metric_info"]

    rows = ts.sparql_query("FAIR_Metrics", _METRIC_QUERY)["results"]["bindings"]
    metric_info = {}
    for b in rows:
        iri = b["metric"]["value"]
        local = _local(iri)
        label = b["label"]["value"] if "label" in b else local
        if "code" in b:
            code = b["code"]["value"]
            pname = b["pname"]["value"] if "pname" in b else PRINCIPLE_NAMES.get(code)
        else:
            code = PRINCIPLE_CODE_BY_METRIC.get(iri)
            pname = PRINCIPLE_NAMES.get(code)
        metric_info[local] = {
            "label": label,
            "dimension": _local(b["dim"]["value"]) if "dim" in b else None,
            "principle": code,
            "principle_name": pname,
        }
    matrix = _matrix(dataset)
    cache[dataset] = {"triples": triples, "services": SERVICES, "rules": DATASET_ONLY_METRIC_PREFIXES,
                      "matrix": matrix, "metric_info": metric_info}
    _save_cache(cache)
    return matrix, metric_info


def metric_table(dataset: str, force: bool = False) -> pd.DataFrame:
    matrix, metric_info = get_matrix(dataset, force=force)
    enriched = matrix.copy()

    enriched["label"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("label", m)
    )
    enriched["dimension"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("dimension")
    )
    enriched["principle"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("principle")
    )
    enriched["principle_name"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("principle_name")
    )
    grouped = (
        enriched.groupby(["service", "metric", "label", "dimension", "principle", "principle_name"], as_index=False)
        .agg(mean=("value", "mean"), doi_count=("doi", "nunique"), pass_count=("value", lambda s: int((s >= 0.5).sum())))
    )
    grouped["pass_rate"] = grouped["pass_count"] / grouped["doi_count"]
    if grouped.empty:
        # Empty groupby aggs come back as object dtype; the pages round
        # these columns, which needs a numeric dtype.
        grouped["mean"] = grouped["mean"].astype(float)
        grouped["pass_rate"] = grouped["pass_rate"].astype(float)
        grouped["doi_count"] = grouped["doi_count"].astype(float)
    return grouped.drop(columns="pass_count")


def _principle_name_map(metric_info: dict) -> dict:
    """Principle code -> principle name (catalog prefLabel), from metric_info."""
    return {
        info["principle"]: info["principle_name"]
        for info in metric_info.values()
        if info["principle"]
    }


def principle_table(dataset: str, force: bool = False) -> pd.DataFrame:
    matrix, metric_info = get_matrix(dataset, force=force)
    enriched = matrix.copy()
    enriched["principle"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("principle")
    )
    enriched = enriched.dropna(subset=["principle"])
    pivot = enriched.pivot_table(
        index=["principle"], columns="service", values="value", aggfunc="mean"
    )
    row_counts = enriched.groupby("principle")["doi"].nunique()
    codes = sorted(set(enriched["principle"]))
    table = pd.DataFrame(
        {
            "principle": pd.Categorical(codes, categories=codes, ordered=True),
        }
    )
    for service in SERVICES:
        series = pivot[service] if service in pivot.columns else pd.Series(dtype=float)
        table[f"mean_{service}"] = table["principle"].map(series)
    table["doi_count"] = table["principle"].map(row_counts)
    name_map = _principle_name_map(metric_info)
    table["name"] = table["principle"].map(lambda c: name_map.get(c, c))
    return table.reset_index(drop=True)


def service_agreement(dataset: str, force: bool = False) -> pd.DataFrame:
    """Where the three services agree / disagree, per FAIR principle."""
    matrix, metric_info = get_matrix(dataset, force=force)
    enriched = matrix.copy()
    enriched["principle"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("principle")
    )
    enriched = enriched.dropna(subset=["principle"])
    name_map = _principle_name_map(metric_info)

    per_doi = enriched.pivot_table(
        index=["principle", "doi"], columns="service", values="value", aggfunc="mean"
    ).reset_index()
    services = list(SERVICES)
    for s in services:
        if s not in per_doi.columns:
            per_doi[s] = pd.NA
    per_doi = per_doi[["principle", "doi", *services]]

    rows = []
    for principle, group in per_doi.groupby("principle", sort=False):
        present = [s for s in services if group[s].notna().any()]
        scores = group[present].astype(float)
        spread = (scores.max(axis=1) - scores.min(axis=1)).mean() if len(present) > 1 else 0.0
        if len(present) == 1:
            exact = float("nan")
        else:
            pairs = (scores.iloc[:, i] == scores.iloc[:, i + 1] for i in range(len(present) - 1))
            exact = pd.concat(pairs, axis=1).all(axis=1).mean()
        corr = scores.corr(method="spearman").iloc[0, 1:].mean() if len(group) > 2 and len(present) > 1 else float("nan")
        means = {s: scores[s].mean() for s in present}
        rows.append(
            {
                "principle": principle,
                "name": name_map.get(principle, principle),
                **{f"mean_{s}": means.get(s, float("nan")) for s in services},
                "spread": spread,
                "exact_agreement": exact,
                "correlation": corr,
                "doi_count": len(group),
            }
        )
    columns = [
        "principle",
        "name",
        *(f"mean_{s}" for s in SERVICES),
        "spread",
        "exact_agreement",
        "correlation",
        "doi_count",
    ]
    table = pd.DataFrame(rows, columns=columns)
    return table.sort_values("spread", ascending=False).reset_index(drop=True)


def dimension_scores(dataset: str, force: bool = False) -> dict:
    matrix, metric_info = get_matrix(dataset, force=force)
    enriched = matrix.copy()
    enriched["dimension"] = enriched["metric"].map(
        lambda m: metric_info.get(m, {}).get("dimension")
    )
    grouped = enriched.groupby("dimension")["value"].mean()
    return {k: float(v) for k, v in grouped.items()}
