from datetime import datetime

import streamlit as st

from fairer.service_health import (HEALTH_ICONS, SERVICE_KEYS, SERVICE_NAMES,
                            apply_health_to_selection, check_all_services,
                            health_is_current, publish_health)

st.title("Service Status")
st.caption(
    "Reachability of the external evaluation services used on the \"Evaluate a Publication\" page: "
    "FAIR Champion, F-UJI and FAIR-Checker."
)

st.markdown(
    "The check runs one lightweight probe per service in parallel:\n\n"
    "- **FAIR Champion** – fetches the algorithm registry, a cheap GET that "
    "only needs the service to be up.\n"
    "- **F-UJI** – sends an empty evaluation request; a fast validation "
    "error (HTTP 400) proves the API is alive.\n"
    "- **FAIR-Checker** – runs a full evaluation of an example DOI, so it is "
    "the slowest probe (up to ~45 s, three attempts).\n\n"
    "Timeouts: 3 s to connect, 15 s to read. Unavailable services are "
    "deselected on the \"Evaluate a Publication\" page – you can re-enable them there at any time."
)

if st.button("Check service status"):
    with st.spinner("Checking external evaluation services ..."):
        health = check_all_services()
    publish_health(health, datetime.now())
    apply_health_to_selection(health)

health = st.session_state.get("service_health")

if health:
    with st.container(border=True):
        _age = " (current)" if health_is_current() else ""
        st.caption(
            f"Status of the external evaluation services (as of "
            f"{st.session_state.get('service_health_at', '?')}){_age} – "
            "unavailable services are deselected on the \"Evaluate a Publication\" page and can be "
            "re-enabled there."
        )
        for _key in SERVICE_KEYS:
            _entry = health.get(_key)
            if _entry is None:
                st.markdown(f"⚪ **{SERVICE_NAMES[_key]}** – not checked in this session")
            else:
                st.markdown(f"{HEALTH_ICONS[_entry['status']]} **{_entry['service']}** – {_entry['detail']}")
else:
    st.info("No check has been run yet in this session – click \"Check service status\" above.")
