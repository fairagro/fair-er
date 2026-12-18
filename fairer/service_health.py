import os
import threading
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


# ── One shared status for all visitors ────────────────────────────────────────
# The probes run on the server and their result is shared by every session
# (st.cache_resource), so visitors see the status right away instead of having
# to start a check themselves. A result is current for HEALTH_CHECK_TTL_SECONDS;
# after that, the next page view starts a new check in the background. Nobody
# visiting means no probing at all (the FAIR-Checker probe runs a full
# evaluation, so it should not run more often than needed).
HEALTH_CHECK_TTL_SECONDS = 600
# A manual "check now" is refused within this many seconds of the last check,
# so the external services cannot be hammered from the page.
MIN_RECHECK_SECONDS = 60


@st.cache_resource
def _shared() -> dict:
    return {"lock": threading.Lock(), "health": {}, "thread": None}


def _store(results: dict) -> None:
    now = datetime.now()
    state = _shared()
    with state["lock"]:
        for key, entry in results.items():
            state["health"][key] = {**entry, "checked_at": now}


def _run_all() -> None:
    try:
        _store(check_all_services())
    finally:
        _shared()["thread"] = None


def shared_health() -> dict:
    """The last known status per service key (copies; may be incomplete)."""
    state = _shared()
    with state["lock"]:
        return {k: dict(v) for k, v in state["health"].items()}


def entry_is_current(entry: dict | None) -> bool:
    return bool(entry) and (
        datetime.now() - entry["checked_at"]
    ).total_seconds() < HEALTH_CHECK_TTL_SECONDS


def check_running() -> bool:
    thread = _shared()["thread"]
    return thread is not None and thread.is_alive()


def seconds_since_last_check() -> float | None:
    health = shared_health()
    if not health:
        return None
    newest = max(e["checked_at"] for e in health.values())
    return (datetime.now() - newest).total_seconds()


def ago(when: datetime) -> str:
    """'just now' / '5 min ago' – relative, so the server's time zone (UTC in
    the container) does not matter."""
    minutes = int((datetime.now() - when).total_seconds() // 60)
    return "just now" if minutes < 1 else f"{minutes} min ago"


def ensure_fresh(wait: bool = False, force: bool = False) -> bool:
    """Start a check of all services if the shared result is missing or old.

    force=True checks now (e.g. the "Check now" button), but not within
    MIN_RECHECK_SECONDS of the last check. With wait=True the call blocks
    until the check is done; otherwise it returns at once and the result
    shows up on a later page view. Returns True if a check was started.
    """
    health = shared_health()
    stale = any(not entry_is_current(health.get(k)) for k in SERVICE_KEYS)
    if force:
        age = seconds_since_last_check()
        stale = age is None or age >= MIN_RECHECK_SECONDS
    started = False
    state = _shared()
    with state["lock"]:
        thread = state["thread"]
        if stale and (thread is None or not thread.is_alive()):
            thread = threading.Thread(target=_run_all, name="service-health", daemon=True)
            state["thread"] = thread
            thread.start()
            started = True
    if wait and thread is not None:
        thread.join()
    return started


def check_one(key: str) -> dict:
    """Probe one service now (after a failed evaluation) and share the result."""
    entry = SINGLE_CHECKS[key]()
    _store({key: entry})
    return shared_health()[key]


def apply_health_to_selection() -> None:
    """Deselect unavailable services on the Evaluate page, once per new result.

    Only services this function deselected itself are selected again once
    they are back, so a service the user switched off stays off. Must run
    before the service checkboxes are drawn.
    """
    health = shared_health()
    deselected = st.session_state.setdefault("health_deselected", set())
    seen = st.session_state.setdefault("health_applied", {})
    for key, svc in (("include_fuji", "fuji"), ("include_champion", "champion"), ("include_fc", "fc")):
        entry = health.get(svc)
        if entry is None or seen.get(svc) == entry["checked_at"]:
            continue
        seen[svc] = entry["checked_at"]
        if entry["status"] != "ok":
            if st.session_state.get(key, True):
                st.session_state[key] = False
                deselected.add(svc)
        elif svc in deselected:
            st.session_state[key] = True
            deselected.discard(svc)
