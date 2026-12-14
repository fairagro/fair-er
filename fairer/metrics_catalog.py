"""Detailed catalog of the metrics used by the three FAIR evaluation
services, built from the FAIRagro metric vocabulary
(``catalog/FAIR_data_quality_metrics.ttl``) and the
service-specific groupings in ``metric_mappings.py``.

Structure (per service):
    service
      -> dimension (findability / accessibility / interoperability /
         reusability, with the dimension's vocabulary definition)
        -> principle (F1, A1.1, R1.3, ...)
          -> metrics (name, code, and the vocabulary definition, which
             describes what exactly the test checks)

The About page renders this catalog as nested expanders with tables.
"""

import re

from rdflib import Namespace

from fairer.metric_mappings import (
    champion_metric_mapping,
    fc_metric_mapping,
    fuji_metric_mapping_v05,
    fuji_metric_mapping_v08,
)
from fairer.rdf_cache import DQV, FAIRAGRO, PRINCIPLE_CODE_BY_METRIC, PRINCIPLE_NAMES, metrics_graph

SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")

DIMENSION_ORDER = ("findability", "accessibility", "interoperability", "reusability")


def _local(uri) -> str:
    return str(uri).split("#")[-1]


def _dim_key(uri) -> str:
    return _local(uri)


def _principle_sort(code: str):
    m = re.match(r"([FAIR])(\d)(?:\.(\d))?$", code)
    if not m:
        return (9, 0, 0)
    return (ord(m.group(1)) - 70, int(m.group(2)), int(m.group(3) or 0))


def _metric_entry(uri):
    definition = metrics_graph.value(uri, SKOS.definition)
    return {
        "uri": uri,
        "name": str(metrics_graph.value(uri, SKOS.prefLabel)),
        "code": str(metrics_graph.value(uri, SKOS.altLabel)),
        "definition": str(definition) if definition is not None else "",
        "dimension": _dim_key(metrics_graph.value(uri, DQV.inDimension)),
    }


def _dimensions_from_metric_list(metric_entries):
    """Group metric entries by dimension, then by principle."""
    dimensions = {}
    for entry in metric_entries:
        dim = dimensions.setdefault(
            entry["dimension"],
            {"dimensions": {}, "principles": {}},
        )
        dim["principles"].setdefault(entry["principle"], []).append(entry)
    ordered = {}
    for dim_key in DIMENSION_ORDER:
        dim = dimensions.get(dim_key)
        if not dim:
            continue
        uri = FAIRAGRO[dim_key]
        principles = []
        for code in sorted(dim["principles"], key=_principle_sort):
            principles.append(
                {
                    "code": code,
                    "name": PRINCIPLE_NAMES.get(code, ""),
                    "metrics": dim["principles"][code],
                }
            )
        ordered[dim_key] = {
            "name": str(metrics_graph.value(uri, SKOS.prefLabel)),
            "definition": str(metrics_graph.value(uri, SKOS.definition)),
            "principles": principles,
        }
    return ordered


def _fuji_entries(mapping):
    return [
        {**_metric_entry(uri), "principle": PRINCIPLE_CODE_BY_METRIC.get(str(uri), "")}
        for _code, uri in mapping.items()
    ]


def _champion_entries():
    entries = []
    for _ref, uri in champion_metric_mapping.items():
        entry = _metric_entry(uri)
        entry["principle"] = PRINCIPLE_CODE_BY_METRIC.get(str(uri), "")
        entries.append(entry)
    return entries


def _fc_entries():
    entries = []
    for _code, uri in fc_metric_mapping.items():
        entry = _metric_entry(uri)
        entry["principle"] = PRINCIPLE_CODE_BY_METRIC.get(str(uri), "")
        entries.append(entry)
    return entries


SERVICE_META = {
    "champion": {
        "name": "FAIR Champion (Gen3 core tests)",
        "intro": (
            "[FAIR Champion](https://tools.ostrails.eu/champion/) is the benchmark assessment platform "
            "of the [OStrails](https://ostrails.github.io/) ecosystem, driven by the FAIRsharing and "
            "FAIRmetrics groups. It is the successor of the deprecated FAIR Evaluation Services (FES) "
            "and runs the core OSTrails tests with the Generation 3 FAIR metrics. "
            "FAIR-ER asks the service to run the algorithm "
            "**\"All Core OSTrails Tests using Gen3 Metrics and Tests\"** for the metadata of the "
            "given DOI; each test below is tested exactly as described in the vocabulary definition. "
            "The service does not store its results – the DQV graph in FAIR-ER is the permanent record."
        ),
    },
    "fuji": {
        "name": "F-UJI Automated FAIR Data Assessment Tool",
        "intro": (
            "[F-UJI](https://www.f-uji.net/) is a web service designed to programmatically assess the "
            "FAIRness of research data objects at the dataset level. "
            "Developed under the umbrella of the FAIRsFAIR project, F-UJI evaluates datasets based on the "
            "FAIRsFAIR Data Object Assessment Metrics (DOAM). "
            "Each DOAM metric consists of one or more sub-tests, listed below individually. "
            "FAIR-ER requests metric version **v0.8** from the service (the 30 sub-tests below); "
            "if the service answers with the older v0.5 set (41 sub-tests), the mapping is detected "
            "automatically and the legacy set is listed further down."
        ),
    },
    "fc": {
        "name": "FAIR Checker (FC)",
        "intro": (
            "[FAIR-Checker](https://fair-checker.france-bioinformatique.fr/) is a web tool and API for "
            "assessing how FAIR digital resources are, and for helping data providers improve the quality "
            "of their resources. "
            "It is developed by the interoperability working group of the French Institute for "
            "Bioinformatics (IFB), the French node of ELIXIR, and is open source under the MIT license. "
            "FAIR-Checker works on the metadata of a resource, with a focus on Semantic Web and Knowledge "
            "Graph standards: it looks for structured RDF metadata, checks whether the terms used are "
            "known in major ontology registries, and tests for licence, provenance and access-rights "
            "information. "
            "Several metrics have a weak and a strong level (see the definitions below); FAIR-ER rescales "
            "the raw results to a 0–1 range so that they can be compared with the other tools. "
            "For details, see the "
            "[FAIR-Checker about page](https://fair-checker.france-bioinformatique.fr/about) and the "
            "publication by Gaignard et al. (2023) in the Journal of Biomedical Semantics "
            "([doi:10.1186/s13326-023-00289-5](https://doi.org/10.1186/s13326-023-00289-5))."
        ),
    },
}


def build_catalog():
    """Return the three service sections in display order (Champion, FUJI, FC)."""
    services = []

    services.append(
        {
            **SERVICE_META["champion"],
            "style": "champion",
            "dimensions": _dimensions_from_metric_list(_champion_entries()),
            "legacy": None,
        }
    )

    services.append(
        {
            **SERVICE_META["fuji"],
            "style": "fuji",
            "dimensions": _dimensions_from_metric_list(_fuji_entries(fuji_metric_mapping_v08)),
            "legacy": {
                "title": "Legacy metric set (v0.5) – 41 sub-tests",
                "note": (
                    "Older F-UJI service versions report the v0.5 Data Object Assessment Metrics with "
                    "finer-grained sub-tests. FAIR-ER detects the metric version in the service response "
                    "and maps the results accordingly, so evaluations performed against a v0.5 service "
                    "use the metrics below."
                ),
                "dimensions": _dimensions_from_metric_list(_fuji_entries(fuji_metric_mapping_v05)),
            },
        }
    )

    services.append(
        {
            **SERVICE_META["fc"],
            "style": "fc",
            "dimensions": _dimensions_from_metric_list(_fc_entries()),
            "legacy": None,
        }
    )

    return services
