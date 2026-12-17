"""Build the per-run DQV graph for one DOI (ontology redesign 2026-12-11).

IRI scheme (see ~/opencode/fairagro/ontology-redesign-plan.md):

    https://doi.org/<doi>                             dcat:Dataset
    https://fairagro.net/access/<doi_seg>             dcat:Distribution
    https://fairagro.net/quality/<doi_seg>/<run_id>   dqv:QualityMetadata (per-run container)
    https://fairagro.net/activity/<doi_seg>/<run_id>  prov:Activity
    https://fairagro.net/quality/<doi_seg>/<run_id>/mNN  dqv:QualityMeasurement

``doi_seg`` is the bare DOI quoted with ``safe=''`` (robust to weird DOIs,
e.g. 10.1002/(S1097...)); ``run_id`` is ``YYYYmmddTHHMMSSZ`` (UTC) with a
``-2``, ``-3``, ... suffix on collision. Only the services that actually ran
in a run are attributed (prov:wasAttributedTo); every measurement carries
``dqv:computedOn`` (the dataset IRI), the normalised 0-1 ``dqv:value`` and
the native service output as ``fairagro:rawResult``.

Value mapping is unchanged: Champion pass/fail/indeterminate -> 1.0/0.0/0.5;
FUJI and FC scores rescaled to 0-1 (FC raw 0/1/2 fail/weak/strong -> /2).
"""

import re

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, PROV, RDF, RDFS, XSD

from fairer.doi_info_fetcher import get_datacite_doi_info
from fairer.metric_mappings import (
    champion_metric_mapping,
    fc_metric_mapping,
    fuji_metric_mapping_v05,
    fuji_metric_mapping_v08,
)

WRITE_METRICS = False
WRITE_AGENTS = False
WRITE_DIMENSIONS = False

# Namespaces
FAIRAGRO = Namespace("https://fairagro.net/ontology#")
FAIRCHECKER = Namespace("https://fair-checker.france-bioinformatique.fr/data/")
DCAT = Namespace("http://www.w3.org/ns/dcat#")
DCTERMS = Namespace("http://purl.org/dc/terms/")
DQV = Namespace("http://www.w3.org/ns/dqv#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
FOAF = Namespace("http://xmlns.com/foaf/0.1/")

# Base for publisher/agent nodes derived from a normalised publisher name.
AGENT_BASE = "https://fairagro.net/agent/"

# Champion normalised score -> native test result (inverse of the
# pass/fail/indeterminate -> 1.0/0.0/0.5 mapping in Champion_evaluation.py).
_CHAMPION_RAW = {1.0: "pass", 0.0: "fail", 0.5: "indeterminate"}


def _issued_literal(value: str):
    """Map a published-date string to xsd:gYear / gYearMonth / date.

    Datetimes are truncated to the date part. Returns None when the value
    cannot be interpreted as a date (so no dcterms:issued is written)."""
    value = (value or "").strip()
    if re.fullmatch(r"\d{4}", value):
        return Literal(value, datatype=XSD.gYear)
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return Literal(value, datatype=XSD.gYearMonth)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", value)
    if m:
        return Literal(m.group(1), datatype=XSD.date)
    return None


def _agent_iri(name: str) -> URIRef:
    """Stable IRI for a publisher name so equal names share one node."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return URIRef(f"{AGENT_BASE}{slug or 'unknown'}")

# Read the metrics and checkers Turtle files into separate graphs
metrics_graph = Graph()
metrics_graph.parse("catalog/FAIR_data_quality_metrics.ttl", format='turtle')

checkers_graph = Graph()
checkers_graph.parse("catalog/FAIR_quality_services.ttl", format='turtle')


def make_run_id(runs_dir: str | Path = "runs") -> str:
    """UTC run id (YYYYmmddTHHMMSSZ); on collision append -2, -3, ... ."""
    base = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    taken = (
        {path.name for path in Path(runs_dir).iterdir()}
        if Path(runs_dir).is_dir()
        else set()
    )
    candidate, n = base, 2
    while candidate in taken:
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def create_dqv_representation(
    doi: str,
    champion_evaluation_result: dict,
    fuji_evaluation_result: dict,
    fc_evaluation_result: dict,
    start_time: datetime,
    end_time: datetime,
    run_id: str | None = None,
):
    """Create the per-run DQV representation for one DOI.

    Returns an rdflib Graph, or None when no DataCite information is
    available for the DOI. The graph holds exactly one run: the dataset
    node (IRI = the DOI) with one dqv:hasQualityMetadata pointer, the
    minimal distribution, the run container with all measurements and
    the activity. In the triplestore the dataset node accumulates one
    pointer per run (append-only); the per-run file carries the pointer
    for that run only.
    """
    dataset_info = get_datacite_doi_info(doi)
    if not dataset_info:
        return None

    # Versionserkennung anhand eines typischen FUJI v0.8-Schlüssels
    if "FsF-F1-01MD-1" in fuji_evaluation_result:
        fuji_metric_mapping = fuji_metric_mapping_v08
        print("Using F-UJI v0.8 metric mapping")
    else:
        fuji_metric_mapping = fuji_metric_mapping_v05
        print("Using F-UJI v0.5 metric mapping")

    g = Graph()

    # Bind namespaces
    g.bind("dcat", DCAT)
    g.bind("dcterms", DCTERMS)
    g.bind("dqv", DQV)
    g.bind("skos", SKOS)
    g.bind("fairagro", FAIRAGRO)
    g.bind("prov", PROV)
    g.bind("fairchecker", FAIRCHECKER)
    g.bind("foaf", FOAF)

    # Normalize: strip full URL prefix if present, keep bare DOI
    bare_doi = doi.replace("https://doi.org/", "").replace("http://doi.org/", "")

    # For use in IRI path segments - encode everything (robust to weird DOIs)
    doi_seg = quote(bare_doi, safe='')

    dataset_uri = URIRef(f"https://doi.org/{bare_doi}")
    distribution_uri = URIRef(f"https://fairagro.net/access/{doi_seg}")
    run_id = run_id or make_run_id()
    quality_metadata_uri = URIRef(f"https://fairagro.net/quality/{doi_seg}/{run_id}")
    quality_checking_activity_uri = URIRef(f"https://fairagro.net/activity/{doi_seg}/{run_id}")

    champion_service_uri = FAIRAGRO["FAIRChampion"]
    fuji_service_uri = FAIRAGRO["FUJIAutomatedFAIRDataAssessmentTool"]
    fc_service_uri = FAIRAGRO["FAIRChecker"]

    # Only the services that ACTUALLY ran in this run are attributed.
    services_that_ran = []
    if champion_evaluation_result:
        services_that_ran.append(champion_service_uri)
    if fuji_evaluation_result:
        services_that_ran.append(fuji_service_uri)
    if fc_evaluation_result:
        services_that_ran.append(fc_service_uri)

    # Adding dataset information (IRI = the DOI)
    g.add((dataset_uri, RDF.type, DCAT.Dataset))
    title = (dataset_info.get("title") or "").strip()
    if title and title.upper() != "N/A":
        g.add((dataset_uri, DCTERMS.title, Literal(title, lang="en")))
    g.add((dataset_uri, DCTERMS.identifier, Literal(bare_doi)))
    issued = _issued_literal(dataset_info.get("published_date"))
    if issued is not None:
        g.add((dataset_uri, DCTERMS.issued, issued))
    publisher = (dataset_info.get("publisher") or "").strip()
    if publisher and publisher.upper() != "N/A":
        publisher_uri = _agent_iri(publisher)
        g.add((dataset_uri, DCTERMS.publisher, publisher_uri))
        g.add((publisher_uri, RDF.type, FOAF.Agent))
        g.add((publisher_uri, FOAF.name, Literal(publisher, lang="en")))
    g.add((dataset_uri, DCAT.distribution, distribution_uri))
    g.add((dataset_uri, DQV.hasQualityMetadata, quality_metadata_uri))

    # Adding the minimal distribution: accessURL = the DOI URL the services
    # actually fetch (no dcterms:format - the registry resource_type is not a
    # file format)
    g.add((distribution_uri, RDF.type, DCAT.Distribution))
    g.add((distribution_uri, DCAT.accessURL, dataset_uri))
    if "byteSize" in dataset_info:
        g.add((distribution_uri, DCAT.byteSize, Literal(dataset_info["byteSize"], datatype=XSD.decimal)))

    # Adding the per-run quality metadata container
    g.add((quality_metadata_uri, RDF.type, DQV.QualityMetadata))
    g.add((quality_metadata_uri, PROV.wasGeneratedBy, quality_checking_activity_uri))
    for service_uri in services_that_ran:
        g.add((quality_metadata_uri, PROV.wasAttributedTo, service_uri))

    # Adding quality checking activity
    g.add((quality_checking_activity_uri, RDF.type, PROV.Activity))
    g.add((quality_checking_activity_uri, RDFS.label,
           Literal("The checking of the dataset's quality", lang="en")))
    g.add((quality_checking_activity_uri, PROV.used, dataset_uri))
    for service_uri in services_that_ran:
        g.add((quality_checking_activity_uri, PROV.wasAssociatedWith, service_uri))
    g.add((quality_checking_activity_uri, PROV.startedAtTime, Literal(start_time.isoformat(), datatype=XSD.dateTime)))
    g.add((quality_checking_activity_uri, PROV.endedAtTime, Literal(end_time.isoformat(), datatype=XSD.dateTime)))

    if WRITE_DIMENSIONS:
        # Adding category and dimensions from the metrics_graph
        category_uri = FAIRAGRO["FAIRDataQuality"]
        g.add((category_uri, RDF.type, DQV.Category))
        for s, p, o in metrics_graph.triples((category_uri, None, None)):
            g.add((s, p, o))

        for dimension_key in ("findability", "accessibility", "interoperability", "reusability"):
            dimension_uri = FAIRAGRO[dimension_key]
            g.add((dimension_uri, RDF.type, DQV.Dimension))
            g.add((dimension_uri, DQV.inCategory, category_uri))
            for s, p, o in metrics_graph.triples((dimension_uri, None, None)):
                g.add((s, p, o))

    if WRITE_AGENTS:
        # Adding the quality services that ran in this run
        for service_uri in services_that_ran:
            for s, p, o in checkers_graph.triples((service_uri, None, None)):
                g.add((s, p, o))

    # Adding quality measurements: m01, m02, ... one sequence per run,
    # across all services.
    measurement_uris = []

    def add_measurement(metric_uri, score, raw, service_uri):
        index = len(measurement_uris) + 1
        measurement_uri = URIRef(f"{quality_metadata_uri}/m{index:02d}")

        if WRITE_METRICS:
            # Add metric to the graph
            for s, p, o in metrics_graph.triples((metric_uri, None, None)):
                g.add((s, p, o))

        g.add((measurement_uri, RDF.type, DQV.QualityMeasurement))
        g.add((measurement_uri, DQV.isMeasurementOf, metric_uri))
        g.add((measurement_uri, DQV.computedOn, dataset_uri))
        g.add((measurement_uri, DQV.value, Literal(score, datatype=XSD.float)))
        g.add((measurement_uri, FAIRAGRO.rawResult, Literal(str(raw))))
        g.add((measurement_uri, PROV.wasAttributedTo, service_uri))
        g.add((measurement_uri, PROV.wasGeneratedBy, quality_checking_activity_uri))
        g.add((measurement_uri, PROV.generatedAtTime, Literal(end_time.isoformat(), datatype=XSD.dateTime)))
        measurement_uris.append(measurement_uri)

    # FAIR Champion measurements (raw = native pass/fail/indeterminate)
    for test_ref, metric_uri in champion_metric_mapping.items():
        if test_ref not in champion_evaluation_result:
            continue
        score = champion_evaluation_result[test_ref]
        raw = _CHAMPION_RAW.get(score, str(score))
        add_measurement(metric_uri, score, raw, champion_service_uri)

    # FUJI measurements (raw = native earned/total ratio)
    for sub_metric, score in fuji_evaluation_result.items():
        metric_uri = fuji_metric_mapping.get(sub_metric)
        if not metric_uri:
            print(f"WARNING: unmapped FUJI metric {sub_metric}")
            continue
        add_measurement(metric_uri, score, score, fuji_service_uri)

    # FAIR-Checker measurements (raw = native 0/1/2 fail/weak/strong)
    for sub_metric, score in fc_evaluation_result.items():
        key = sub_metric.rstrip("/").rsplit("/", 1)[-1].replace(".", "")
        metric_uri = fc_metric_mapping.get(key)
        if not metric_uri:
            print(f"WARNING: unmapped FC metric {sub_metric}")
            continue
        raw = int(round(score * 2))
        add_measurement(metric_uri, score, raw, fc_service_uri)

    # Linking the measurements to the run container (property-based containment)
    for measurement in measurement_uris:
        g.add((quality_metadata_uri, DQV.hasQualityMeasurement, measurement))

    return g


if __name__ == "__main__":
    import sys

    from fairer.Champion_evaluation import champion_evaluate_to_dict
    from fairer.FC_evaluation import fairchecker_evaluate_to_list
    from fairer.FUJI_evaluation import fuji_evaluate_to_list

    doi = sys.argv[1] if len(sys.argv) > 1 else "10.5447/ipk/2017/2"

    # Define the start time before the evaluation
    start_time = datetime.now(timezone.utc)

    # Get the evaluation result from FAIR Champion (returns a tuple: (scores, error_message))
    champion_evaluation_result, champion_error = champion_evaluate_to_dict(doi)
    if champion_error:
        print("FAIR Champion evaluation failed:", champion_error)
    champion_evaluation_result = champion_evaluation_result or {}
    if champion_evaluation_result:
        print("FAIR Champion Evaluation Result:", champion_evaluation_result)

    # Get the evaluation result from FUJI (raises RuntimeError on failure)
    try:
        fuji_evaluation_result = fuji_evaluate_to_list(doi)
    except RuntimeError as e:
        print("FUJI evaluation failed:", e)
        fuji_evaluation_result = {}
    if fuji_evaluation_result:
        print("FUJI Evaluation Result:", fuji_evaluation_result)

    # Get the evaluation result from FAIR-Checker (raises RuntimeError on failure)
    try:
        fc_evaluation_result = fairchecker_evaluate_to_list(doi)
    except RuntimeError as e:
        print("FC evaluation failed:", e)
        fc_evaluation_result = {}
    if fc_evaluation_result:
        print("FC Evaluation Result:", fc_evaluation_result)

    # Define the end time after the evaluation
    end_time = datetime.now(timezone.utc)

    run_id = make_run_id()

    # Create DQV representation
    graph = create_dqv_representation(
        doi,
        champion_evaluation_result,
        fuji_evaluation_result,
        fc_evaluation_result,
        start_time,
        end_time,
        run_id=run_id,
    )
    if graph:
        output_dir = Path("runs") / run_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / f"{doi.replace('/', '_').replace(':', '_')}.ttl"
        output_file.write_text(graph.serialize(format='turtle'), encoding='utf-8')
        print(f"Output written to {output_file}")
    else:
        print("Failed to create DQV representation.")
