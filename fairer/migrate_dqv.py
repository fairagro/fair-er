"""Idempotent migration of the per-run DQV graph to the current form.

Every change is derivable from the existing triples, so the migration
re-sources nothing (no re-evaluation, original timestamps and results are
kept):

  * dcterms:title     : placeholder ("N/A") -> dropped; other titles are
                        kept as they are (the language of an existing
                        plain title is unknown, so no tag is guessed)
  * dcterms:issued    : xsd:integer (or plain) -> xsd:gYear / gYearMonth /
                        date; values that are not a date are kept unchanged
                        and reported
  * dcterms:publisher : plain string -> foaf:Agent node (stable IRI from the
                        normalised name, see dqv_terms.agent_iri) carrying a
                        foaf:name without language tag; existing agent nodes
                        are renamed when the slug rules changed
  * dcat:Distribution : dcterms:format dropped (resource_type is not a format)
  * prov:Activity     : rdfs:label ^^xsd:string -> @en
  * dqv:QualityMeasurement + prov:wasGeneratedBy <activity> added

The transform is idempotent: running it twice yields the same graph.

Usage (from the repository root):

  # Turtle files, e.g. the stored examples
  python -m fairer.migrate_dqv files example_results/*.ttl [--dry-run]

  # The OxyGraph store: exports each named graph, writes a backup, migrates
  # and replaces the graph. Always try --dry-run first, on a copy.
  python -m fairer.migrate_dqv store [--dataset bonares ...] [--dry-run]
                                     [--reload-catalog] [--backup-dir DIR]
"""

import argparse
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef, RDF
from rdflib.namespace import DCAT, DCTERMS, PROV, RDFS, XSD

from fairer.dqv_terms import AGENT_BASE, agent_iri, is_placeholder, issued_literal

DQV = Namespace("http://www.w3.org/ns/dqv#")
FOAF = Namespace("http://xmlns.com/foaf/0.1/")

CATALOG_FILES = ("catalog/FAIR_data_quality_metrics.ttl", "catalog/FAIR_quality_services.ttl")


def _rename_node(g, old, new):
    """Replace every occurrence of node `old` by `new` in graph g."""
    for s, p, o in list(g.triples((old, None, None))):
        g.remove((s, p, o))
        g.add((new, p, o))
    for s, p, o in list(g.triples((None, None, old))):
        g.remove((s, p, o))
        g.add((s, p, new))


def migrate_graph(g, stats=None):
    """Apply the migration to one (named) graph or context, in place.

    `stats` (a Counter) collects what was changed; it is returned."""
    stats = Counter() if stats is None else stats

    # 1. dcterms:title: drop placeholders; real titles stay as they are
    for ds, title in list(g.subject_objects(DCTERMS.title)):
        if isinstance(title, Literal) and is_placeholder(str(title)):
            g.remove((ds, DCTERMS.title, title))
            stats["title placeholder dropped"] += 1

    # 2. dcterms:issued: re-derive the datatype (skip already proper ones,
    #    keep and report values that are not recognisable dates)
    for ds, issued in list(g.subject_objects(DCTERMS.issued)):
        if not isinstance(issued, Literal):
            continue
        if issued.datatype in (XSD.gYear, XSD.gYearMonth, XSD.date):
            continue
        new = issued_literal(str(issued))
        if new is None:
            stats["issued kept (not a date): " + str(issued)] += 1
            continue
        g.remove((ds, DCTERMS.issued, issued))
        g.add((ds, DCTERMS.issued, new))
        stats["issued retyped"] += 1

    # 3a. dcterms:publisher: literal -> foaf:Agent node
    for ds, pub in list(g.subject_objects(DCTERMS.publisher)):
        if not isinstance(pub, Literal):
            continue
        g.remove((ds, DCTERMS.publisher, pub))
        name = str(pub).strip()
        if is_placeholder(name):
            stats["publisher placeholder dropped"] += 1
            continue
        pub_uri = agent_iri(name)
        g.add((ds, DCTERMS.publisher, pub_uri))
        g.add((pub_uri, RDF.type, FOAF.Agent))
        g.add((pub_uri, FOAF.name, Literal(name)))
        stats["publisher literal -> node"] += 1

    # 3b. agent nodes: foaf:name without language tag, IRI per current slug rules
    for node in list(g.subjects(RDF.type, FOAF.Agent)):
        if not str(node).startswith(AGENT_BASE):
            continue
        for name in list(g.objects(node, FOAF.name)):
            if isinstance(name, Literal) and (name.language or name.datatype):
                g.remove((node, FOAF.name, name))
                g.add((node, FOAF.name, Literal(str(name))))
                stats["agent name tag removed"] += 1
        names = {str(n) for n in g.objects(node, FOAF.name)}
        if len(names) != 1:
            stats["agent node with %d names left as is" % len(names)] += 1
            continue
        new = agent_iri(names.pop())
        if new != node:
            _rename_node(g, node, new)
            stats["agent node renamed"] += 1

    # 4. drop dcat:Distribution dcterms:format
    for dist in list(g.subjects(RDF.type, DCAT.Distribution)):
        for fmt in list(g.objects(dist, DCTERMS.format)):
            g.remove((dist, DCTERMS.format, fmt))
            stats["distribution format dropped"] += 1

    # 5. prov:Activity rdfs:label (plain or ^^xsd:string) -> @en; the label
    #    is the fixed English sentence written by doi_to_dqv
    for act in list(g.subjects(RDF.type, PROV.Activity)):
        for label in list(g.objects(act, RDFS.label)):
            if isinstance(label, Literal) and not label.language:
                g.remove((act, RDFS.label, label))
                g.add((act, RDFS.label, Literal(str(label), lang="en")))
                stats["activity label tagged"] += 1

    # 6. dqv:QualityMeasurement + prov:wasGeneratedBy <activity>
    for qm in list(g.subjects(RDF.type, DQV.QualityMetadata)):
        act = g.value(qm, PROV.wasGeneratedBy)
        if act is None:
            stats["run container without activity"] += 1
            continue
        for m in list(g.objects(qm, DQV.hasQualityMeasurement)):
            if g.value(m, PROV.wasGeneratedBy) is None:
                g.add((m, PROV.wasGeneratedBy, act))
                stats["measurement linked to activity"] += 1
    return stats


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


def _check_idempotent(g, label):
    snapshot = set(g)
    migrate_graph(g)
    assert set(g) == snapshot, f"not idempotent: {label}"


def _report(label, before, after, stats):
    print(f"{label}: {before} -> {after} triples")
    for key, n in sorted(stats.items()):
        print(f"    {n:6d}  {key}")


def migrate_turtle_file(path, dry_run=False):
    """Migrate a single-graph Turtle file (e.g. example_results/*.ttl)."""
    g = Graph()
    g.parse(str(path), format="turtle")
    before = len(g)
    stats = migrate_graph(g)
    _report(path, before, len(g), stats)
    _check_idempotent(g, path)
    if not dry_run:
        Path(path).write_text(g.serialize(format="turtle"), encoding="utf-8")
    return g


def migrate_store(datasets, dry_run=True, reload_catalog=False, backup_dir=None):
    """Migrate named graphs of the OxyGraph store in place.

    Each graph is exported as N-Triples and backed up to `backup_dir`
    before anything is written; only changed graphs are replaced."""
    from fairer import triplestore as ts  # needs the app's .env / requests

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = Path(backup_dir or f"output/migration_backup_{stamp}")
    backup.mkdir(parents=True, exist_ok=True)
    print(f"store: {ts.OXIGRAPH_URL}  backup: {backup}  {'(dry run)' if dry_run else ''}")

    def safe(name):
        return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)

    for name in datasets:
        data = ts.download_graph(name)
        if data is None:
            print(f"{name}: graph not found, skipped")
            continue
        (backup / f"{safe(name)}.nt").write_bytes(data)
        g = Graph()
        g.parse(data=data, format="nt")
        before_set = set(g)
        stats = migrate_graph(g)
        _report(name, len(before_set), len(g), stats)
        _check_idempotent(g, name)
        if set(g) == before_set:
            print("    unchanged")
        elif not dry_run:
            ts.replace_graph(name, g.serialize(format="nt", encoding="utf-8"), "application/n-triples")
            print("    written")

    if reload_catalog:
        name = ts.FAIR_METRICS_DATASET
        current = Graph()
        data = ts.download_graph(name)
        if data is not None:
            (backup / f"{safe(name)}.nt").write_bytes(data)
            current.parse(data=data, format="nt")
        new = Graph()
        for path in CATALOG_FILES:
            new.parse(path, format="turtle")
        removed, added = len(set(current) - set(new)), len(set(new) - set(current))
        print(f"{name}: {len(current)} -> {len(new)} triples (-{removed} / +{added})")
        if not dry_run and (removed or added):
            ts.replace_graph(name, new.serialize(format="nt", encoding="utf-8"), "application/n-triples")
            print("    written")


def main():
    ap = argparse.ArgumentParser(
        description="Migrate FAIR-ER DQV data to the current form (idempotent)."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("files", help="migrate Turtle file(s) in place")
    f.add_argument("paths", nargs="+")
    f.add_argument("--dry-run", action="store_true", help="report only, do not write")

    s = sub.add_parser("store", help="migrate named graphs in the OxyGraph store")
    s.add_argument("--dataset", action="append",
                   help="logical dataset (repeatable); default: all RDI datasets and demo")
    s.add_argument("--dry-run", action="store_true", help="report only, do not write")
    s.add_argument("--reload-catalog", action="store_true",
                   help="replace the FAIR_Metrics graph with the catalog TTL files")
    s.add_argument("--backup-dir", help="where to put the N-Triples backups")

    args = ap.parse_args()
    if args.cmd == "files":
        for p in args.paths:
            migrate_turtle_file(p, dry_run=args.dry_run)
    else:
        from fairer.triplestore import RDI_DATASETS
        migrate_store(args.dataset or RDI_DATASETS + ["demo"], dry_run=args.dry_run,
                      reload_catalog=args.reload_catalog, backup_dir=args.backup_dir)
    print("done")


if __name__ == "__main__":
    main()
