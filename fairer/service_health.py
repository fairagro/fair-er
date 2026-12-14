import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

CONNECT_TIMEOUT = 3
READ_TIMEOUT = 15

EXAMPLE_DOI = os.getenv("EXAMPLE_DOI", "10.20387/bonares-b4h2-yd8t")


def check_fuji() -> dict:
    # Leerer POST an /evaluate: API antwortet sofort mit 400 (validierung) -> Service lebt.
    # (GET openapi.json ist in einigen FUJI-Image-Versionen kaputt, daher kein GET-Check.)
    from fairer.FUJI_evaluation import FUJI_URL, fuji_auth

    url = FUJI_URL
    start = time.monotonic()
    try:
        response = requests.post(url, json={}, auth=fuji_auth,
                                 timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
        ms = int((time.monotonic() - start) * 1000)
        if response.status_code == 401:
            return {"service": "FUJI", "status": "degraded",
                    "detail": f"API responds, but authentication failed (HTTP 401) ({ms} ms)", "ms": ms}
        if 400 <= response.status_code < 500:
            return {"service": "FUJI", "status": "ok",
                    "detail": f"API responds (HTTP {response.status_code}, as expected) ({ms} ms)", "ms": ms}
        if response.status_code == 200:
            return {"service": "FUJI", "status": "ok",
                    "detail": f"API responds (HTTP 200) ({ms} ms)", "ms": ms}
        return {"service": "FUJI", "status": "offline",
                "detail": f"API responds with unexpected HTTP {response.status_code} ({ms} ms)", "ms": ms}
    except requests.exceptions.RequestException as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"service": "FUJI", "status": "offline",
                "detail": f"{url} unreachable: {type(e).__name__} ({ms} ms)", "ms": ms}


def check_champion() -> dict:
    from fairer.Champion_evaluation import CHAMPION_BASE

    # The algorithm registry is a cheap GET that only needs the service to be up.
    target = CHAMPION_BASE + "/algorithms"
    start = time.monotonic()
    try:
        response = requests.get(target, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
        ms = int((time.monotonic() - start) * 1000)
        if response.status_code == 200:
            return {"service": "Champion", "status": "ok",
                    "detail": f"algorithm registry {target} reachable ({ms} ms)", "ms": ms}
        return {"service": "Champion", "status": "offline",
                "detail": f"{target} answered with HTTP {response.status_code} ({ms} ms)", "ms": ms}
    except requests.exceptions.RequestException as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"service": "Champion", "status": "offline",
                "detail": f"{target} unreachable: {type(e).__name__} ({ms} ms)", "ms": ms}


def check_fairchecker() -> dict:
    from fairer.FC_evaluation import (fetch_fairchecker, identified_test_results,
                               parse_fairchecker_response, total_test_results)

    params = {"url": f"https://doi.org/{EXAMPLE_DOI}"}
    start = time.monotonic()
    try:
        entries = fetch_fairchecker(params, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT), max_attempts=3)
        ms = int((time.monotonic() - start) * 1000)
        if not isinstance(entries, list):
            return {"service": "FAIR-Checker", "status": "degraded",
                    "detail": f"response is not a list: {type(entries).__name__} ({ms} ms)", "ms": ms}
        if entries:
            valid = parse_fairchecker_response(entries)
            if not valid:
                return {"service": "FAIR-Checker", "status": "degraded",
                        "detail": f"API responds, but without usable metric results "
                                  f"({len(entries)} entries, {total_test_results(entries)} "
                                  f"test results, {identified_test_results(entries)} "
                                  f"with test reference) ({ms} ms)", "ms": ms}
            return {"service": "FAIR-Checker", "status": "ok",
                    "detail": f"{len(valid)} valid measurements for {EXAMPLE_DOI} ({ms} ms)", "ms": ms}
        return {"service": "FAIR-Checker", "status": "ok",
                "detail": f"API responds, no evaluation for {EXAMPLE_DOI} ({ms} ms)", "ms": ms}
    except requests.exceptions.HTTPError as e:
        ms = int((time.monotonic() - start) * 1000)
        status = e.response.status_code if e.response is not None else "?"
        return {"service": "FAIR-Checker", "status": "offline",
                "detail": f"HTTP {status} ({ms} ms)", "ms": ms}
    except RuntimeError as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"service": "FAIR-Checker", "status": "degraded",
                "detail": f"response not usable: {e} ({ms} ms)", "ms": ms}
    except requests.exceptions.RequestException as e:
        ms = int((time.monotonic() - start) * 1000)
        return {"service": "FAIR-Checker", "status": "offline",
                "detail": f"unreachable: {type(e).__name__} ({ms} ms)", "ms": ms}


SINGLE_CHECKS = {"fuji": check_fuji, "champion": check_champion, "fc": check_fairchecker}

SERVICE_KEYS = ("fuji", "champion", "fc")

SERVICE_NAMES = {"fuji": "F-UJI", "champion": "FAIR Champion", "fc": "FAIR-Checker"}

HEALTH_ICONS = {"ok": "🟢", "degraded": "🟡", "offline": "🔴"}


def check_all_services() -> dict:
    results = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {key: executor.submit(fn) for key, fn in SINGLE_CHECKS.items()}
        for key, future in futures.items():
            results[key] = future.result()
    return results


# A health check is considered current within this window (the same 10-minute
# length the previous on-page cache used); the FAIR-ER page reuses a current
# result instead of re-probing after a failed evaluation.
HEALTH_CHECK_TTL_SECONDS = 600


def publish_health(health: dict, health_at: datetime) -> None:
    st.session_state["service_health"] = health
    st.session_state["service_health_at"] = health_at.strftime("%H:%M:%S")
    st.session_state["service_health_ts"] = health_at.timestamp()


def health_is_current() -> bool:
    ts = st.session_state.get("service_health_ts")
    return bool(ts) and (datetime.now().timestamp() - ts) < HEALTH_CHECK_TTL_SECONDS


def apply_health_to_selection(health: dict) -> None:
    """Deselect the unavailable services on the FAIR-ER page (once per check).

    Entries missing from a partial result keep their current selection, so the
    user can still re-select a service that was reported unavailable.
    """
    for key, svc in (("include_fuji", "fuji"), ("include_champion", "champion"), ("include_fc", "fc")):
        entry = health.get(svc)
        if entry is not None:
            st.session_state[key] = entry["status"] == "ok"
