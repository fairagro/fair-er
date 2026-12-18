from rdflib import Graph, URIRef
from rdflib.namespace import RDFS
from collections import defaultdict
from fairer.rdf_cache import FAIRAGRO, metrics_graph
from urllib.parse import unquote
import re
import requests

# The three evaluation services, keyed by the service IRI (stable identity -
# never by the label string).
SERVICE_IRIS = {
    "champion": FAIRAGRO["FAIRChampion"],
    "fuji": FAIRAGRO["FUJIAutomatedFAIRDataAssessmentTool"],
    "fc": FAIRAGRO["FAIRChecker"],
}
SERVICE_KEY_BY_IRI = {str(service): key for key, service in SERVICE_IRIS.items()}

# Display names from the service catalog (rdfs:label of each
# prov:SoftwareAgent in catalog/FAIR_quality_services.ttl).
_service_catalog = Graph()
_service_catalog.parse(
    "catalog/FAIR_quality_services.ttl", format="turtle"
)
SERVICE_LABELS = {
    str(service): str(_service_catalog.value(service, RDFS.label))
    for service in SERVICE_IRIS.values()
}


_DOI_URL_PREFIXES = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
    "doi.org/",
    "dx.doi.org/",
    "doi:",
)


def normalize_doi_input(raw: str) -> str:
    """Normalisiert eine DOI-Eingabe: URL-Decoding (%2F -> /), Entfernen von
    doi.org-URL-Präfixen und wegwerfen von Leerzeichen/Slash am Ende.
    Beispiel: 'https://doi.org/10.5447%2Fipk%2F2012%2F3' -> '10.5447/ipk/2012/3'
    """
    s = unquote(raw.strip())
    low = s.lower()
    for prefix in _DOI_URL_PREFIXES:
        if low.startswith(prefix):
            s = s[len(prefix):]
            break
    return s.rstrip("/")


# A DOI: "10.", a registrant code, "/" and a suffix. The suffix allows the
# characters real DOIs use (including the <>[] of old SICI DOIs) but nothing
# that could change the URL it is put into: no whitespace, quotes, ?, #, @,
# backslash or braces. Every request built from it goes to a fixed host
# (doi.org, DataCite, Crossref, OpenAlex), so an entry can never make the
# server contact an address of the visitor's choice.
_DOI_CHARS = r"10\.\d{4,9}/[-._;()/:<>\[\]+A-Za-z0-9]+"
_DOI_EXACT = re.compile(rf"^{_DOI_CHARS}$")
_DOI_SEARCH = re.compile(_DOI_CHARS)


def doi_from_input(raw: str) -> tuple[str | None, bool]:
    """The DOI in one entry of the DOI field, and whether it had to be
    pulled out of a longer text such as a repository link.

    Returns (doi, extracted). doi is None when the entry holds no DOI;
    then nothing may be requested for it.
    """
    text = normalize_doi_input(raw)
    if _DOI_EXACT.match(text):
        return text, False
    match = _DOI_SEARCH.search(text)
    if not match:
        return None, False
    # Punctuation glued to the end of a link or sentence is not part of it.
    return match.group(0).rstrip(".,;:/"), True


def validate_doi(doi: str) -> bool:
    doi_regex_primary = r'^10\.\d{4,9}/[-._;()/:A-Z0-9]+$'
    doi_regex_secondary = r'\b(10\.[0-9]{4,}(?:\.[0-9]+)*/(?:(?!["&\'])\S)+)\b'

    # Check if the DOI matches the primary regex pattern (case insensitive)
    if re.match(doi_regex_primary, doi, re.IGNORECASE):
        print(f"DOI {doi} matches the primary regex pattern. Returning True.")
        return True
    else:
        print(f"DOI {doi} does not match the primary regex pattern. Checking against the secondary pattern...")

    # Check if the DOI matches the secondary regex pattern (case insensitive)
    if re.match(doi_regex_secondary, doi, re.IGNORECASE):
        print(f"DOI {doi} matches the secondary regex pattern. Returning True.")
        return True
    else:
        print(f"DOI {doi} does not match the secondary regex pattern. Attempting to resolve...")

    # Construct the DOI URL using the proxy server
    doi_url = f"https://doi.org/{doi}"
    try:
        response = requests.head(doi_url, allow_redirects=True, timeout=10)

        # If the DOI resolves successfully, return True
        if response.status_code == 200:
            print(f"DOI {doi} resolved successfully with status code 200. Returning True.")
            return True
        else:
            print(f"DOI {doi} did not resolve successfully. Status code: {response.status_code}. Returning False.")
    except requests.exceptions.RequestException as e:
        print(f"Error occurred while attempting to resolve DOI {doi}: {e}. Returning False.")

    return False


def extract_scores_from_rdf(graph: Graph) -> dict:
    # Initialize scores dictionaries for Champion, FUJI and FC
    champion_scores = defaultdict(list)
    fuji_scores = defaultdict(list)
    fc_scores = defaultdict(list)

    print("Starting extraction of scores from RDF...")

    # Helper function to determine the dimension of a metric
    def get_dimension(metric_uri: URIRef) -> str:
        query = """
        PREFIX dqv: <http://www.w3.org/ns/dqv#>
        SELECT ?dimension
        WHERE {
            ?metric dqv:inDimension ?dimension .
        }
        """
        result = metrics_graph.query(query, initBindings={'metric': metric_uri})
        for row in result:
            if "findability" in row.dimension:
                return "findability_score"
            elif "accessibility" in row.dimension:
                return "accessibility_score"
            elif "interoperability" in row.dimension:
                return "interoperability_score"
            elif "reusability" in row.dimension:
                return "reusability_score"
        return None

    # SPARQL-like query to extract the metrics, values, and the service they are attributed to
    for measurement, metric, value, service in graph.query(
        """
        PREFIX dqv: <http://www.w3.org/ns/dqv#>
        PREFIX prov: <http://www.w3.org/ns/prov#>
        SELECT ?measurement ?metric ?value ?service
        WHERE {
            ?measurement a dqv:QualityMeasurement ;
                          dqv:isMeasurementOf ?metric ;
                          dqv:value ?value ;
                          prov:wasAttributedTo ?service .
        }
        """
    ):
        # Get the score value as a float
        score_value = float(value.toPython())

        # Get the dimension of the metric
        dimension = get_dimension(metric)
        if dimension:
            # Determine if it's a Champion, FUJI or FC measurement by the
            # service IRI of prov:wasAttributedTo (unknown services, e.g.
            # legacy rows, are skipped)
            key = SERVICE_KEY_BY_IRI.get(str(service))
            if key == "champion":
                champion_scores[dimension].append(score_value)
            elif key == "fuji":
                fuji_scores[dimension].append(score_value)
            elif key == "fc":
                fc_scores[dimension].append(score_value)

    # Calculate the average score for each category
    champion_averages = {k: sum(v) / len(v) if v else 0.0 for k, v in champion_scores.items()}
    fuji_averages = {k: sum(v) / len(v) if v else 0.0 for k, v in fuji_scores.items()}
    fc_averages = {k: sum(v) / len(v) if v else 0.0 for k, v in fc_scores.items()}

    print(f"Calculated Champion averages: {champion_averages}")
    print(f"Calculated FUJI averages: {fuji_averages}")
    print(f"Calculated FC averages: {fc_averages}")

    return {
        "champion": champion_averages,
        "fuji": fuji_averages,
        "fc": fc_averages,
    }
