"""Read-only SPARQL guard for the demo SPARQL Explorer.

OxyGraph's /query endpoint executes both SPARQL queries and SPARQL Update
statements, so free-form user input has to be validated before it reaches
the store. The guard has three layers:

1. rdflib's SPARQL query parser – only SELECT / ASK / CONSTRUCT / DESCRIBE
   parse as queries; INSERT, DELETE, LOAD, CLEAR, DROP and multi-statement
   input are rejected as write operations, malformed SPARQL is rejected
   with a parse-error message.
2. Keyword backstop – with comments, string literals and variables masked
   out, the first significant token must be a query keyword, so update
   statements can never slip through even if the parser changes.
3. No federated queries – SERVICE would make the store itself send HTTP
   requests to any address, including internal services (SSRF), so it is
   rejected both in the parse tree and as a keyword.
4. Result cap – SELECT / CONSTRUCT / DESCRIBE queries without a top-level
   LIMIT get one appended, and an existing top-level LIMIT above the cap
   is reduced to it, so no query can pull unbounded result sets.
"""

import re

from rdflib.plugins.sparql import parser as _sparql_parser

# Maximum number of rows the demo endpoint will return for one query.
MAX_ROWS = 1000

# Tokens that may legally start a SPARQL query (case-insensitive).
_ALLOWED_FIRST_TOKENS = ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE", "PREFIX", "BASE")

# SERVICE as a keyword (not part of a prefixed name or an IRI), followed by
# its target: an IRI, a variable, SILENT or a prefixed name.
_SERVICE_KEYWORD = re.compile(r"(?<![\w:/#.\-])SERVICE\s+(?:SILENT\b|[<?$\w])", re.IGNORECASE)

SERVICE_MESSAGE = (
    "Federated queries (SERVICE) are not allowed in this instance: "
    "queries can only read the data in this store."
)


class ReadOnlyQueryError(Exception):
    """Raised when the input is not a valid read-only SPARQL query."""


def _mask_non_code(text: str) -> str:
    """Return a copy of the query where comments, string literals and
    variables are replaced by spaces (same length, so offsets are kept)."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "#":  # line comment
            j = text.find("\n", i)
            j = n if j == -1 else j + 1
            out.append(" " * (j - i))
            i = j
        elif c in "\"'":  # string literal
            quote = c
            if text.startswith(quote * 3, i):
                j = text.find(quote * 3, i + 3)
                j = n if j == -1 else j + 3
            else:
                j = i + 1
                while j < n and text[j] != quote:
                    j += 2 if text[j] == "\\" else 1
                j = min(j + 1, n)
            out.append(" " * (j - i))
            i = j
        elif c == "?":  # variable (keep the '?' so LIMIT ?x stays detectable)
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            out.append("?" + " " * (j - i - 1))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _query_type(parsed) -> str:
    node = str(parsed[1]) if len(parsed) > 1 else ""
    if node.startswith("SelectQuery"):
        return "SELECT"
    if node.startswith("AskQuery"):
        return "ASK"
    if node.startswith("ConstructQuery"):
        return "CONSTRUCT"
    if node.startswith("DescribeQuery"):
        return "DESCRIBE"
    return "UNKNOWN"


def assert_readonly(query: str) -> str:
    """Validate that `query` is a read-only SPARQL query.

    Returns the query type ("SELECT", "ASK", "CONSTRUCT" or "DESCRIBE").
    Raises ReadOnlyQueryError for updates, malformed input or anything
    that is not one of the four read-only query forms. Malformed input
    and write operations get distinct error messages.
    """
    message = (
        "Read-only access: only SELECT, ASK, CONSTRUCT, DESCRIBE queries are allowed. "
        "Write operations such as INSERT, DELETE, LOAD, CLEAR or DROP "
        "are rejected in this instance."
    )
    try:
        parsed = _sparql_parser.parseQuery(query)
    except Exception:
        # Distinguish a valid SPARQL *update* (write operation) from plain
        # malformed SPARQL, so the error tells the user which one hit.
        try:
            _sparql_parser.parseUpdate(query)
        except Exception:
            raise ReadOnlyQueryError(
                "This is not valid SPARQL: the query could not be parsed. "
                "Check the syntax — note that SPARQL comments start with '#', "
                "not '--'."
            ) from None
        raise ReadOnlyQueryError(message) from None

    query_type = _query_type(parsed)
    if query_type == "UNKNOWN":
        raise ReadOnlyQueryError(message)

    masked = _mask_non_code(query)
    if "ServiceGraphPattern" in repr(parsed) or _SERVICE_KEYWORD.search(masked):
        raise ReadOnlyQueryError(SERVICE_MESSAGE)

    match = re.search(r"[A-Za-z_][A-Za-z0-9_]*", masked)
    first = match.group(0) if match else ""
    if first.upper() not in _ALLOWED_FIRST_TOKENS:
        raise ReadOnlyQueryError(message)

    return query_type


def _brace_depth(masked: str, pos: int) -> int:
    return masked[:pos].count("{") - masked[:pos].count("}")


def _top_level_limit(matched: str) -> re.Match | None:
    """The top-level (group-pattern depth 0) LIMIT <int> of a masked query.

    SPARQL subqueries nest in curly braces, so depth is counted on the
    masked text (literals and comments already blanked out).
    """
    span = None
    for m in re.finditer(r"LIMIT\s+(\d+)", matched, re.IGNORECASE):
        if _brace_depth(matched, m.start()) == 0:
            span = m
    return span


def strip_sort_and_limit(query: str) -> tuple[str, list[tuple[str, bool]] | None, int | None]:
    """Remove the top-level ORDER BY and/or LIMIT from a query.

    Returns (query_without_sort_or_limit, order_keys, limit) where
    order_keys is a list of (variable, ascending) pairs and limit the
    top-level LIMIT value or None. If the query has no top-level ORDER
    BY, the original query is returned (with the LIMIT stripped when
    present). Queries with an unparseable ORDER BY are returned
    unchanged with order_keys = None, so the caller can fall back to
    running the query as-is.
    """
    masked = _mask_non_code(query)
    limit_match = _top_level_limit(masked)

    order_match = next(
        (
            m
            for m in re.finditer(r"ORDER\s+BY", masked, re.IGNORECASE)
            if _brace_depth(masked, m.start()) == 0
        ),
        None,
    )

    limit = int(limit_match.group(1)) if limit_match else None

    if order_match is None:
        if limit_match is None:
            return query, None, None
        return query[: limit_match.start()].rstrip(), None, limit

    end = limit_match.start() if limit_match and limit_match.start() > order_match.end() else len(masked)
    section = query[order_match.end() : end]
    keys = []
    for tok in re.finditer(r"(ASC|DESC)\s*\(\s*\?(\w+)\s*\)|\?(\w+)", section, re.IGNORECASE):
        if tok.group(2) is not None:
            keys.append((tok.group(2), tok.group(1).upper() != "DESC"))
        else:
            keys.append((tok.group(3), True))
    if not keys:
        return query, None, None

    stripped = query[: order_match.start()]
    if limit_match is not None:
        stripped += query[limit_match.end() :]
    return stripped.rstrip(), keys, limit


def cap_rows(query: str, query_type: str, max_rows: int = MAX_ROWS) -> str:
    """Enforce the result cap on a validated query.

    ASK returns a single boolean, so it is returned unchanged. For the
    other query forms a missing top-level LIMIT is appended and an
    existing one is reduced to `max_rows`.
    """
    if query_type == "ASK":
        return query

    masked = _mask_non_code(query)
    # A variable as limit value (LIMIT ?x) counts as "already limited";
    # the mask blanks string literals, so only a real top-level LIMIT ?x
    # can match.
    if re.search(r"LIMIT\s+\?", masked, re.IGNORECASE):
        return query

    span = _top_level_limit(masked)
    if span is None:
        return query.rstrip() + f" LIMIT {max_rows}"
    if int(span.group(1)) <= max_rows:
        return query

    num_start, num_end = span.span(1)
    return query[:num_start] + str(max_rows) + query[num_end:]


def safe_query(dataset: str, query: str, timeout: int = 30) -> dict:
    """Validate + cap a user query, then run it read-only against a dataset.

    Raises ReadOnlyQueryError before any network traffic if the query is
    not read-only; otherwise behaves like triplestore.sparql_query.
    """
    from fairer.triplestore import sparql_query  # local import to avoid a cycle

    query_type = assert_readonly(query)
    return sparql_query(dataset, cap_rows(query, query_type), timeout=timeout)
