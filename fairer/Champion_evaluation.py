import os

import requests
from dotenv import load_dotenv
from requests.exceptions import ConnectionError as RequestsConnectionError, RequestException

# Load dotenv
load_dotenv()

# FAIR Champion is the successor of the deprecated FAIR Evaluation
# Services (FES): it runs the core OSTrails tests with the Generation 3
# FAIR metrics ("All Core OSTrails Tests using Gen3 Metrics and Tests").
# Call tools.ostrails.eu directly: the w3id.org/FAIR-Champion alias sits
# behind a proxy that times out at 60 s while the evaluation takes longer.
CHAMPION_BASE = os.getenv("CHAMPION_BASE", "https://tools.ostrails.eu/champion")
ALGORITHM_ID = os.getenv("CHAMPION_ALGORITHM_ID", "1UvHnRkKy3KZMlWdIdB7rz0LrBZJXpPibAgmTXJwRO_0")
CHAMPION_URL = os.getenv(
    "CHAMPION_URL", CHAMPION_BASE + f"/assess/algorithm/d/{ALGORITHM_ID}"
)

# (connect timeout, read timeout) in seconds; override via .env
CHAMPION_CONNECT_TIMEOUT = float(os.getenv("CHAMPION_CONNECT_TIMEOUT", "10"))
CHAMPION_READ_TIMEOUT = float(os.getenv("CHAMPION_READ_TIMEOUT", "300"))
CHAMPION_TIMEOUT = (CHAMPION_CONNECT_TIMEOUT, CHAMPION_READ_TIMEOUT)

NUM_CHAMPION_TESTS = 18

# test outcome -> 0-1 score used by the DQV measurements
RESULT_TO_SCORE = {"pass": 1.0, "fail": 0.0, "indeterminate": 0.5}

headers = {
    "accept": "application/json",
    "Content-Type": "application/json",
}


def _bare_doi(data_doi: str | None) -> str:
    return (data_doi or "").replace("https://doi.org/", "").replace("http://doi.org/", "")


def champion_evaluate_to_dict(data_doi: str | None = None) -> tuple[dict | None, str | None]:
    """Run the Gen3 core tests for one DOI.

    Returns ({test_ref: score}, None) on success, (None, error) on failure.
    The keys are the test references of the algorithm response
    (e.g. "LicenseStrong", "MetadataIdentifierUniqe").
    """
    bare_doi = _bare_doi(data_doi)
    if not bare_doi:
        return None, "No DOI given"
    print(f"Running FAIR Champion evaluation for {bare_doi}")

    try:
        response = requests.post(
            CHAMPION_URL,
            json={"guid": bare_doi},
            headers=headers,
            verify=True,
            timeout=CHAMPION_TIMEOUT,
        )
    except RequestsConnectionError as e:
        return None, f"FAIR Champion endpoint unreachable ({type(e).__name__}: {e})"
    except RequestException as e:
        return None, f"FAIR Champion evaluation failed: {e}"

    # 200 and 207 (Multi-Status) both carry the full test results; Champion
    # answers 207 for many DOIs (e.g. BonaRes, e!DAL) without any error.
    if response.status_code == 504:
        return None, ("FAIR Champion timed out on its server (HTTP 504 after about 60 s) – "
                      "the evaluation of this DOI takes longer than the service allows")
    if response.status_code not in (200, 207):
        return None, f"Request failed with status code {response.status_code}"

    try:
        data = response.json()
    except ValueError as e:
        return None, f"Response parsing failed: {e}"

    if data.get("has_errors"):
        return None, "FAIR Champion reported errors during the evaluation"

    test_results = data.get("test_results") or {}
    scores = {}
    missing = []
    for ref, entry in test_results.items():
        result = str(entry.get("result", "")).lower()
        if result in RESULT_TO_SCORE:
            scores[ref] = RESULT_TO_SCORE[result]
        else:
            missing.append(ref)
    if missing:
        print(f"WARNING: skipping Champion tests with unexpected results: {missing}")
    if not scores:
        return None, "No usable test results in the response"

    print(f"champion_evaluate_to_dict_result: {scores}")
    return scores, None


if __name__ == "__main__":
    doi = "10.4228/d7y2-tw27"
    res, err = champion_evaluate_to_dict(doi)
    print(err or res)
