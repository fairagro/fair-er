import streamlit as st

from fairer import service_health as sh

STATUS_WORDS = {"ok": "Available", "degraded": "Limited", "offline": "Unavailable"}

st.title("Service Status")
st.caption(
    "Can the external evaluation services used on \"Evaluate a Publication\" be reached right now?"
)

# The status is checked on the server and shared by all visitors; it is
# refreshed automatically when it is older than 10 minutes. Only the very
# first check after a restart makes the page wait.
if not sh.shared_health():
    with st.spinner("Checking the evaluation services – this takes up to a minute ..."):
        sh.ensure_fresh(wait=True)
else:
    sh.ensure_fresh()


@st.fragment(run_every=3 if sh.check_running() else None)
def _status() -> None:
    health = sh.shared_health()
    running = sh.check_running()
    if not running and st.session_state.pop("status_was_running", False):
        st.rerun()  # the check just finished: redraw with the new result
    if running:
        st.session_state["status_was_running"] = True

    # Traffic light first: one line for everything, then one card per service.
    statuses = [health[k]["status"] for k in sh.SERVICE_KEYS if k in health]
    down = [sh.SERVICE_NAMES[k] for k in sh.SERVICE_KEYS if health.get(k, {}).get("status") == "offline"]
    limited = [sh.SERVICE_NAMES[k] for k in sh.SERVICE_KEYS if health.get(k, {}).get("status") == "degraded"]
    if statuses and all(s == "ok" for s in statuses):
        st.success("All evaluation services are available.", icon=":material/check_circle:")
    elif down:
        st.error(f"Not available: {', '.join(down)}."
                 + (f" Limited: {', '.join(limited)}." if limited else ""), icon=":material/error:")
    elif limited:
        st.warning(f"Limited: {', '.join(limited)}.", icon=":material/warning:")

    cards = st.grid("auto", min_column_width=200, border=True)
    for key in sh.SERVICE_KEYS:
        entry = health.get(key)
        with cards.cell():
            if entry is None:
                st.markdown(f"#### ⚪ {sh.SERVICE_NAMES[key]}")
                st.caption("Not checked yet")
                continue
            st.markdown(f"#### {sh.HEALTH_ICONS[entry['status']]} {sh.SERVICE_NAMES[key]}")
            st.markdown(f"**{STATUS_WORDS[entry['status']]}**")
            st.caption(f"{entry['detail']} · checked {sh.ago(entry['checked_at'])}")

    age = sh.seconds_since_last_check()
    with st.container(horizontal=True, vertical_alignment="center"):
        if running:
            st.caption("Checking the services now – the status updates by itself.")
        elif age is not None:
            st.caption(f"Last checked {'just now' if age < 60 else f'{int(age // 60)} min ago'} · "
                       f"refreshed automatically every {sh.HEALTH_CHECK_TTL_SECONDS // 60} minutes.")
        if st.button("Check now", icon=":material/refresh:", disabled=running,
                     help="Checks all services again (at most once a minute)."):
            if sh.ensure_fresh(force=True):
                st.rerun()
            st.toast("The services were checked less than a minute ago.", icon=":material/schedule:")


_status()

with st.expander("How the check works"):
    st.markdown(
        "The server runs one lightweight probe per service in parallel and shares "
        "the result with all visitors:\n\n"
        "- **FAIR Champion** – fetches the algorithm registry, a cheap GET that "
        "only needs the service to be up.\n"
        "- **F-UJI** – sends an empty evaluation request; a fast validation "
        "error (HTTP 400) proves the API is alive.\n"
        "- **FAIR-Checker** – runs a full evaluation of an example DOI, so it is "
        "the slowest probe (up to ~45 s, three attempts).\n\n"
        "Timeouts: 3 s to connect, 15 s to read. 🟢 available · 🟡 limited "
        "(answers, but not as expected) · 🔴 unavailable.\n\n"
        "Unavailable services are deselected on the \"Evaluate a Publication\" page – "
        "you can re-enable them there at any time."
    )
