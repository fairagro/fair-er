"""Which kind of digital object a DOI points to, and which services apply.

Some evaluation services are designed for datasets only: FAIR Champion
states that its tests are meant for digital objects typed as datasets, so a
journal article fails some of them by design rather than for a FAIR
shortcoming. Such results are kept in the store and shown, but they do not
count towards averages.

The type comes from the DOI registry (DataCite resourceTypeGeneral, Crossref
or OpenAlex type) and is stored as dcterms:type on the dcat:Dataset node.
Registry types are not always precise: repositories register datasets as
"Text" or "Collection", too. So only clearly recognizable publication types
(articles, books, chapters, ...) count as OTHER; every other type, and a
missing type, is treated like a dataset. Older results without a stored type
keep their scores until a type is backfilled (python -m
fairer.backfill_object_types).
"""

DATASET = "dataset"
OTHER = "other"
UNKNOWN = "unknown"

# Metric IRI prefixes of services whose tests only apply to datasets.
# To add F-UJI, append "https://fairagro.net/ontology#FsF-".
DATASET_ONLY_METRIC_PREFIXES = (
    "https://fairagro.net/ontology#Champion-",
)

# Internal tool keys of overview_builder for the same services.
DATASET_ONLY_TOOLS = {"Champion"}

# Registry types (DataCite resourceTypeGeneral, Crossref and OpenAlex type),
# normalized: lower case without "-", "_" and spaces.
PUBLICATION_TYPES = {
    "journalarticle", "article", "book", "bookchapter", "chapter",
    "conferencepaper", "proceedingsarticle", "preprint", "postedcontent",
    "review", "editorial", "letter", "dissertation", "report",
}


def _normalized(value) -> str:
    return str(value or "").strip().lower().replace("-", "").replace("_", "").replace(" ", "")


def registry_type(value) -> str | None:
    """The registry type worth storing, or None for missing/unusable values.

    MIME types (from the JSON-LD fallback's encodingFormat) are not object
    types and are dropped.
    """
    text = str(value or "").strip()
    if not text or text == "N/A" or "/" in text:
        return None
    return text


def object_kind(value) -> str:
    """DATASET, OTHER (a clear publication type) or UNKNOWN for a registry type."""
    text = registry_type(value)
    if text is None:
        return UNKNOWN
    if _normalized(text) == "dataset":
        return DATASET
    return OTHER if _normalized(text) in PUBLICATION_TYPES else UNKNOWN


def sparql_applicability_filter(metric_var: str = "?metric", doi_var: str = "?doi",
                                type_var: str = "?objectType") -> str:
    """SPARQL that drops dataset-only measurements on non-dataset objects.

    Meant to sit inside the WHERE clause next to the measurement pattern
    that binds metric_var and doi_var. Objects without dcterms:type stay in.
    """
    if not DATASET_ONLY_METRIC_PREFIXES:
        return ""
    dataset_only = " || ".join(
        f'STRSTARTS(STR({metric_var}), "{prefix}")' for prefix in DATASET_ONLY_METRIC_PREFIXES
    )
    return (
        f"OPTIONAL {{ {doi_var} <http://purl.org/dc/terms/type> {type_var} }}\n"
        f"  FILTER(!(({dataset_only}) && BOUND({type_var}) && {sparql_is_publication(type_var)}))"
    )


def sparql_is_publication(type_var: str = "?objectType") -> str:
    """SPARQL expression: the bound type is one of PUBLICATION_TYPES."""
    listed = ", ".join(f'"{t}"' for t in sorted(PUBLICATION_TYPES))
    return f'LCASE(REPLACE(STR({type_var}), "[-_ ]", "")) IN ({listed})'
