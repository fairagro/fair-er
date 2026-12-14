import os
import json
from dotenv import load_dotenv
import requests
from typing import Dict, Any, List
from requests.exceptions import ConnectTimeout

# Load dotenv
load_dotenv()

FAIRCHECKER_URL = os.getenv(
    "FAIRCHECKER_URL",
    "https://fair-checker.france-bioinformatique.fr/api/check/metrics_all",
)
FAIRCHECKER_DATA = "https://fair-checker.france-bioinformatique.fr/data/"

# The metrics_all endpoint answers JSON-LD (ftr#TestResult entries). Since the
# server restart after the Nov 2026 outage, the test reference
# (ftr#outputFromTest) is intermittently lost (answers .../test/None). When
# exactly 12 results are present, the metric can be recovered from the result
# position, because the server always runs the tests in this fixed order.
MAX_FETCH_ATTEMPTS = 4
METRIC_ORDER = ["F1A", "F1B", "F2A", "F2B", "A11", "A12", "I1", "I2", "I3", "R11", "R12", "R13"]

_FTR_NS = "https://w3id.org/ftr#"
_PROV_NS = "http://www.w3.org/ns/prov#"

headers = {
    'accept': '*/*',
    'Content-Type': 'application/json'
}

# Example FAIR-Checker evaluation results (metric keys as returned by the API)
fc_evaluation_result_example = {
    'https://fair-checker.france-bioinformatique.fr/data/R13': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/I2': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/F2B': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/R12': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/F1B': 0.0,
    'https://fair-checker.france-bioinformatique.fr/data/A12': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/F1A': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/I3': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/A11': 1.0,
    'https://fair-checker.france-bioinformatique.fr/data/R11': 0.5,
    'https://fair-checker.france-bioinformatique.fr/data/I1': 0.5,
    'https://fair-checker.france-bioinformatique.fr/data/F2A': 0.5
}


def fairchecker_evaluate_to_list(data_doi: str) -> Dict[str, float]:
    if not data_doi:
        raise ValueError("data_doi is required")

    params = {"url": f"https://doi.org/{data_doi}"}

    print(f"Running FAIR-Checker evaluation for DOI {data_doi}")

    try:
        parsed_response = fetch_fairchecker(params, timeout=30)
    except ConnectTimeout:
        print(f"Request timed out when trying to connect to {FAIRCHECKER_URL}")
        raise RuntimeError("FAIR-Checker API is unreachable (timeout).")
    except requests.exceptions.RequestException as e:
        print(f"An error occurred: {e}")
        raise RuntimeError(f"FAIR-Checker API request failed for {data_doi}: {e}")

    print("Request successful!")
    return map_fairchecker_to_metrics(parsed_response)


def fetch_fairchecker(params: dict, timeout, max_attempts: int = MAX_FETCH_ATTEMPTS):
    """Fetch the metrics_all response, retrying structurally incomplete
    answers (not exactly one TestResult per metric). Returns the best raw
    response seen; a complete answer is usable even when some test
    references are lost (see parse_fairchecker_response)."""
    best = None
    best_rank = None
    for attempt in range(1, max_attempts + 1):
        response = requests.get(
            FAIRCHECKER_URL,
            params=params,
            headers={"accept": "application/json"},
            timeout=timeout,
        )
        response.raise_for_status()
        if response.status_code != 200:
            print(f"Request failed with status code {response.status_code}")
            raise RuntimeError(f"FAIR-Checker API request failed with status {response.status_code}")
        try:
            data = response.json()
        except ValueError:
            raise RuntimeError("FAIR-Checker API response is not valid JSON") from None
        if not isinstance(data, list):
            raise RuntimeError(f"FAIR-Checker API response is not a list: {type(data).__name__}")
        total = total_test_results(data)
        rank = (total == len(METRIC_ORDER), identified_test_results(data))
        if best_rank is None or rank > best_rank:
            best, best_rank = data, rank
        if total == len(METRIC_ORDER):
            return best
        print(f"FC response {attempt}/{max_attempts}: {total} TestResults "
              f"({len(METRIC_ORDER)} expected), retrying")
    return best


def _is_test_result(entry: dict) -> bool:
    return "TestResult" in {t.rsplit("#", 1)[-1] for t in entry.get("@type", [])}


def _test_reference(entry: dict) -> str:
    """Metric code from ftr#outputFromTest, or '' when the server lost it
    (answers .../test/None after the Nov 2026 outage)."""
    refs = entry.get(_FTR_NS + "outputFromTest") or []
    if not refs or not isinstance(refs[0], dict):
        return ""
    return (refs[0].get("@id") or "").rsplit("/", 1)[-1]


def _test_results_sorted(data: List[dict]) -> List[dict]:
    """TestResult entries sorted by execution time (prov#generatedAtTime) -
    the order in which the server runs the tests."""
    entries = [e for e in data if isinstance(e, dict) and _is_test_result(e)]
    entries.sort(key=lambda e: (e.get(_PROV_NS + "generatedAtTime") or [{}])[0].get("@value", ""))
    return entries


def total_test_results(data: List[dict]) -> int:
    return len(_test_results_sorted(data))


def identified_test_results(data: List[dict]) -> int:
    return sum(1 for e in _test_results_sorted(data) if _test_reference(e) not in ("", "None"))


def _position_reliable(entries: List[dict]) -> bool:
    return len(entries) == len(METRIC_ORDER) and all(
        (e.get(_PROV_NS + "generatedAtTime") or [{}])[0].get("@value") for e in entries)


def parse_fairchecker_response(data: List[dict]) -> Dict[str, float]:
    """Map the metrics_all JSON-LD response to metric data URI -> score.

    The endpoint answers a mixed list of ftr#TestResult (one per FAIR
    metric), ftr#TestExecutionActivity and occasionally ftr#Test definition
    entries. Each TestResult carries prov#value (0 fail / 1 weak / 2 strong)
    and ftr#outputFromTest -> .../test/<metric>; scores are normalised to
    0 / 0.5 / 1.0, matching the output the rest of the pipeline expects.
    When the server loses a test reference (test/None) but all 12 results
    are present, the metric is recovered from the result position: the
    server always runs the tests in METRIC_ORDER.
    """
    results: Dict[str, float] = {}
    entries = _test_results_sorted(data)
    positional = _position_reliable(entries)

    for index, entry in enumerate(entries):
        metric = _test_reference(entry)
        if metric in ("", "None") and positional:
            metric = METRIC_ORDER[index]
        if metric in ("", "None"):
            continue
        value_raw = (entry.get(_PROV_NS + "value") or [{}])[0].get("@value")
        if value_raw is None:
            continue
        try:
            value = float(value_raw)
        except (TypeError, ValueError):
            continue
        results[FAIRCHECKER_DATA + metric] = value / 2
    return results


def map_fairchecker_to_metrics(data: List[dict]) -> Dict[str, float]:
    results = parse_fairchecker_response(data)
    print(results)
    return results


def write_jsonld(data: Any, doi: str) -> None:
    safe = doi.replace("/", "_")
    path = f"output/{safe}.jsonld"

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    fairchecker_evaluate_to_list("10.20387/BONARES-42HW-3J53")
