"""Add the registry object type (dcterms:type) to stored results that lack it.

Results evaluated before the type was recorded have no dcterms:type, so
dataset-only services count for them like for datasets. This script looks up
the type of each such DOI (DataCite, then Crossref, then OpenAlex) and adds
one triple per DOI. It only adds triples; nothing is deleted or replaced.

Usage:
    python -m fairer.backfill_object_types --dry-run   # report only
    python -m fairer.backfill_object_types             # add the types
    python -m fairer.backfill_object_types --dataset bonares
"""

import argparse
from collections import Counter

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS

from fairer import triplestore as ts
from fairer.doi_info_fetcher import get_datacite_doi_info
from fairer.object_types import object_kind, registry_type

_UNTYPED_QUERY = """PREFIX dcat: <http://www.w3.org/ns/dcat#>
PREFIX dcterms: <http://purl.org/dc/terms/>
SELECT DISTINCT ?d WHERE {
  ?d a dcat:Dataset .
  FILTER NOT EXISTS { ?d dcterms:type ?t }
}"""


def backfill(dataset: str, dry_run: bool) -> Counter:
    rows = ts.sparql_query(dataset, _UNTYPED_QUERY, timeout=120)["results"]["bindings"]
    kinds = Counter()
    g = Graph()
    for b in rows:
        iri = b["d"]["value"]
        doi = iri.removeprefix("https://doi.org/")
        value = registry_type(get_datacite_doi_info(doi).get("resource_type"))
        kinds[object_kind(value)] += 1
        print(f"  {doi}: {value or 'no type found'}")
        if value is not None:
            g.add((URIRef(iri), DCTERMS.type, Literal(value)))
    if len(g) and not dry_run:
        ts.upload_graph(dataset, g.serialize(format="turtle").encode("utf-8"), content_type="text/turtle")
    print(f"{dataset}: {len(rows)} without type -> {dict(kinds)}"
          f"{' (dry run, nothing written)' if dry_run else f', {len(g)} types added'}")
    return kinds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", help="one logical dataset (default: all RDI datasets and demo)")
    parser.add_argument("--dry-run", action="store_true", help="look up and report, write nothing")
    args = parser.parse_args()
    datasets = [args.dataset] if args.dataset else ts.RDI_DATASETS + ["demo"]
    present = set(ts.list_graphs())
    for dataset in datasets:
        if dataset in present:
            backfill(dataset, args.dry_run)


if __name__ == "__main__":
    main()
