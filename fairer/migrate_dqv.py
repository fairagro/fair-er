"""Idempotent migration of the per-run DQV graph to the current form.

Every change is derivable from the existing triples, so the migration
re-sources nothing (no re-evaluation, original timestamps and results are
kept):

  * dcterms:title     : plain "N/A" -> dropped; other plain literals -> @en
  * dcterms:issued    : xsd:integer (or plain) -> xsd:gYear / gYearMonth / date
  * dcterms:publisher : plain string -> foaf:Agent node (stable IRI from the
                        normalised name) carrying a foaf:name
  * dcat:Distribution : dcterms:format dropped (resource_type is not a format)
  * prov:Activity     : rdfs:label ^^xsd:string -> @en
  * dqv:QualityMeasurement + prov:wasGeneratedBy <activity> added

The transform is idempotent: running it twice yields the same graph.
"""

import argparse
import re
from pathlib import Path

from rdflib import (
    Dataset,
    Graph,
    Literal,
    Namespace,
    URIRef,
    RDF,
)
from rdflib.namespace import DCAT, DCTERMS, PROV, RDFS, XSD

DQV = Namespace("http://www.w3.org/ns/dqv#")
FOAF = Namespace("http://xmlns.com/foaf/0.1/")
AGENT_BASE = "https://fairagro.net/agent/"


def _issued_literal(value):
    value = (value or "").strip()
    if re.fullmatch(r"\d{4}", value):
        return Literal(value, datatype=XSD.gYear)
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return Literal(value, datatype=XSD.gYearMonth)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", value)
    if m:
        return Literal(m.group(1), datatype=XSD.date)
    return None


def _agent_iri(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return URIRef(f"{AGENT_BASE}{slug or 'unknown'}")


def migrate_graph(g):
    """Apply the migration to one (named) graph or context, in place."""
    # 1. dcterms:title: drop "N/A", lang-tag the rest (skip already tagged)
    for ds, title in list(g.subject_objects(DCTERMS.title)):
        if not isinstance(title, Literal) or title.language:
            continue
        g.remove((ds, DCTERMS.title, title))
        if str(title) != "N/A":
            g.add((ds, DCTERMS.title, Literal(str(title), lang="en")))

    # 2. dcterms:issued: re-derive the datatype (skip already proper)
    for ds, issued in list(g.subject_objects(DCTERMS.issued)):
        if not isinstance(issued, Literal):
            continue
        if issued.datatype in (XSD.gYear, XSD.gYearMonth, XSD.date):
            continue
        g.remove((ds, DCTERMS.issued, issued))
        new = _issued_literal(str(issued))
        if new is not None:
            g.add((ds, DCTERMS.issued, new))

    # 3. dcterms:publisher: literal -> foaf:Agent node (skip if already a node)
    for ds, pub in list(g.subject_objects(DCTERMS.publisher)):
        if not isinstance(pub, Literal):
            continue
        name = str(pub)
        pub_uri = _agent_iri(name)
        g.remove((ds, DCTERMS.publisher, pub))
        g.add((ds, DCTERMS.publisher, pub_uri))
        g.add((pub_uri, RDF.type, FOAF.Agent))
        g.add((pub_uri, FOAF.name, Literal(name, lang="en")))

    # 4. drop dcat:Distribution dcterms:format
    for dist in g.subjects(RDF.type, DCAT.Distribution):
        for fmt in list(g.objects(dist, DCTERMS.format)):
            g.remove((dist, DCTERMS.format, fmt))

    # 5. prov:Activity rdfs:label (plain or ^^xsd:string) -> @en
    for act in g.subjects(RDF.type, PROV.Activity):
        for label in list(g.objects(act, RDFS.label)):
            if isinstance(label, Literal) and not label.language:
                g.remove((act, RDFS.label, label))
                g.add((act, RDFS.label, Literal(str(label), lang="en")))

    # 6. dqv:QualityMeasurement + prov:wasGeneratedBy <activity>
    for qm in g.subjects(RDF.type, DQV.QualityMetadata):
        act = g.value(qm, PROV.wasGeneratedBy)
        if act is None:
            continue
        for m in list(g.objects(qm, DQV.hasQualityMeasurement)):
            if g.value(m, PROV.wasGeneratedBy) is None:
                g.add((m, PROV.wasGeneratedBy, act))
    return g


def migrate_conjunctive(ds):
    """Apply the migration to every named graph (and the default graph).

    Operates on a rdflib Dataset: each named graph is migrated via
    get_context(iri) so that new triples (publisher nodes, wasGeneratedBy)
    keep their named-graph membership."""
    for g in list(ds.graphs()):
        gid = g.identifier
        key = gid if isinstance(gid, URIRef) else URIRef(str(gid))
        if str(key) == "urn:x-rdflib:default":
            continue
        migrate_graph(ds.get_context(key))
    if len(ds.default_context):
        migrate_graph(ds.default_context)
    return ds


def migrate_turtle_file(path, dry_run=False):
    """Migrate a single-graph Turtle file (e.g. example_results/*.ttl)."""
    g = Graph()
    g.parse(str(path), format="turtle")
    before = len(g)
    migrate_graph(g)
    after = len(g)
    # idempotency: a second pass must be a no-op
    second = set(g)
    migrate_graph(g)
    assert set(g) == second, f"not idempotent: {path}"
    print(f"{path}: {before} -> {after} triples")
    if not dry_run:
        Path(path).write_text(g.serialize(format="turtle"), encoding="utf-8")
    return g


def main():
    ap = argparse.ArgumentParser(
        description="Migrate FAIR-ER DQV Turtle files to the current form (idempotent)."
    )
    ap.add_argument("paths", nargs="+", help="Turtle file(s) to migrate in place")
    ap.add_argument("--dry-run", action="store_true", help="report only, do not write")
    args = ap.parse_args()
    for p in args.paths:
        migrate_turtle_file(p, dry_run=args.dry_run)
    print("done")


if __name__ == "__main__":
    main()
