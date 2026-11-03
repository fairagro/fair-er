"""Streamlit rendering of the deterministic FAIR overview (see overview_builder.py)."""

import streamlit as st

from overview_builder import TOOL_ORDER

LEVEL_LABEL = {"high": "High priority", "medium": "Medium priority", "low": "Low priority"}
LEVEL_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}
STATUS_ICON = {"pass": "✅", "partial": "🟡", "fail": "❌"}


def render_overview(overview: dict) -> None:
    st.subheader("Overview of the assessment")
    st.write(overview["headline"])

    if not overview["tools"]:
        return

    # ---- priorities ---------------------------------------------------------
    priorities = overview["priorities"]
    st.markdown("#### What to improve first")
    if not priorities:
        st.success("All checks were fully met. Nothing to improve.")
    for p in priorities:
        flagged = f"{len(p['tools_flagging'])} of {len(p['tools_checking'])} tool(s)"
        header = (
            f"{LEVEL_ICON[p['level']]} {p['principle']} – {p['title']} "
            f"({LEVEL_LABEL[p['level']]}, flagged by {flagged})"
        )
        with st.expander(header, expanded=p["level"] == "high"):
            st.markdown(f"**Recommendation:** {p['advice']}")
            st.markdown("**What the tools found:**")
            for e in p["items"]:
                st.markdown(f"- {STATUS_ICON[e['status']]} **{e['tool']}** – {e['label']} ({e['score']:.0%}): {e['text']}")

    # ---- details --------------------------------------------------------------
    st.markdown("#### All checks by tool")
    tabs = st.tabs([t for t in TOOL_ORDER if t in overview["details"]])
    for tab, tool in zip(tabs, [t for t in TOOL_ORDER if t in overview["details"]]):
        with tab:
            counts = overview["tools"][tool]["counts"]
            st.caption(
                f"{counts['pass']} fully met, {counts['partial']} partly met, {counts['fail']} not met"
            )
            current = None
            for e in overview["details"][tool]:
                if e["dimension"] != current:
                    current = e["dimension"]
                    st.markdown(f"**{current}**")
                st.markdown(
                    f"- {STATUS_ICON[e['status']]} {e['principle']} · {e['label']} ({e['score']:.0%}): {e['text']}"
                )

    if overview["unmapped"]:
        with st.expander("Metrics without a prepared text"):
            st.write(", ".join(overview["unmapped"]))
