import os
import sys

import streamlit as st

from fairer import config

# Ensure the repository root (where the ``fairer`` package lives) is on the
# import path regardless of the working directory the server was started
# from. Streamlit runs the pages in the same process, so this also covers
# the ``from fairer import ...`` imports in app_pages/*.py.
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Static-asset URL prefix. Behind a path-based reverse proxy (public
# daten.ktbl.de/fairness-tool) the absolute /app/static/... asset URLs must
# carry the proxy path, otherwise the browser requests them at the domain
# root and the proxy 404s them (the sidebar logo + the bundled Fira Sans
# fonts). Set PUBLIC_URL_PREFIX in .env.demo on the public box; leave it
# empty for direct-access deploys (e.g. the companion demo).
_STATIC_PREFIX = os.getenv("PUBLIC_URL_PREFIX", "").rstrip("/")


def _static(html: str) -> str:
    return html.replace("/app/static/", _STATIC_PREFIX + "/app/static/")


# Define pages, grouped by what the visitor wants to do. The app's main
# purpose - the FAIRness of the FAIRagro RDIs - comes first; the RDI
# Overview is the landing page.
advanced = [st.Page("app_pages/sparql_explorer.py", title="SPARQL Explorer", icon="🔍")]
if not config.demo:
    advanced.append(st.Page("app_pages/ai_chat.py", title="AI Analysis", icon="🤖"))

pages = {
    "Analysis": [
        st.Page("app_pages/rdi_overview.py", title="RDI Overview", icon="🏠", default=True),
        st.Page("app_pages/rdi_evaluation.py", title="RDI Details", icon="📈"),
        st.Page("app_pages/browse_publications.py", title="Browse Publications", icon="🗂️"),
        st.Page("app_pages/fair_evaluation.py", title="Evaluate a Publication", icon="📊"),
    ],
    "Advanced": advanced,
    "Info": [
        st.Page("app_pages/service_status.py", title="Service Status", icon="🩺"),
        # st.Page("app_pages/resource_uploader.py", title="Resource Uploader", icon="📁"),
        st.Page("app_pages/about.py", title="About", icon="ℹ️"),
    ],
}

# Configure navigation
pg = st.navigation(pages)

# Set the page configuration AFTER defining navigation
st.set_page_config(page_title="FAIR-ER – The FAIR Evaluation Repository", page_icon="🌐", layout="wide")

# FAIRagro branding in the sidebar: green gradient background, white
# navigation text, the FAIRagro logo (CC0, from fairagro.net) and the
# GitHub link. The FAIRagro house font (Fira Sans) is bundled under
# static/fonts and served via /app/static/ (enableStaticServing).
st.sidebar.markdown(
    _static("""<style>
@font-face {
  font-family: "Fira Sans"; font-style: normal; font-weight: 400; font-display: swap;
  src: url("/app/static/fonts/FiraSans-400.woff2") format("woff2");
}
@font-face {
  font-family: "Fira Sans"; font-style: normal; font-weight: 500; font-display: swap;
  src: url("/app/static/fonts/FiraSans-500.woff2") format("woff2");
}
@font-face {
  font-family: "Fira Sans"; font-style: normal; font-weight: 600; font-display: swap;
  src: url("/app/static/fonts/FiraSans-600.woff2") format("woff2");
}
@font-face {
  font-family: "Fira Sans"; font-style: normal; font-weight: 700; font-display: swap;
  src: url("/app/static/fonts/FiraSans-700.woff2") format("woff2");
}

section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #2e6b4a 0%, #22523a 55%, #17402c 100%);
}
a[data-testid="stSidebarNavLink"] {
  color: #ffffff !important;
  /* Persistent, subtle pill on every entry so the pages are recognizable
     as clickable without hovering (the active page is additionally bold). */
  background-color: rgba(255, 255, 255, 0.07);
}
/* The label lives in a styled span with its own theme color, so it needs
   its own override; the active page is additionally bold. */
a[data-testid="stSidebarNavLink"] > span {
  color: #ffffff !important;
}
a[data-testid="stSidebarNavLink"]:hover {
  background-color: rgba(255, 255, 255, 0.22) !important;
}
/* Section headers of the grouped navigation (Analysis / Advanced / Info). */
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * {
  color: #dff3d8 !important;
  font-weight: 600;
  letter-spacing: 0.04em;
}
a[data-testid="stSidebarNavLink"] svg {
  color: #ffffff !important;
}
section[data-testid="stSidebar"] a {
  color: #ffffff;
}
section[data-testid="stSidebar"] a:hover {
  color: #dff3d8;
}
/* FAIRagro logo: white card with a brand-green border so the dark-green
   logo stays readable on the green sidebar. */
a.fairagro-logo {
  display: inline-block;
  background: #ffffff;
  border: 2px solid #6ABF5C;
  border-radius: 10px;
  padding: 10px 14px;
}
a.fairagro-logo img {
  display: block;
  width: 190px;
  height: auto;
}
a.fairagro-logo:hover {
  border-color: #93d484;
  box-shadow: 0 3px 14px rgba(0, 0, 0, 0.35);
}
/* Page titles in the dark brand green. */
h1 {
  color: #17402c;
}
 </style>"""),
    unsafe_allow_html=True,
)
st.sidebar.markdown(
    _static("""<a class="fairagro-logo" href="https://fairagro.net" target="_blank"
       rel="noopener" aria-label="FAIRagro website">
       <img src="/app/static/fairagro_logo.png" alt="FAIRagro"></a>"""),
    unsafe_allow_html=True,
)
st.sidebar.markdown("---")

# GitHub Repository Link in Sidebar
repo_url = "https://github.com/fairagro/fair-er"
st.sidebar.markdown(
    f'<a href="{repo_url}" target="_blank" style="text-decoration: none; font-weight: bold;">🔗 GitHub Repository</a>',
    unsafe_allow_html=True,
)

# Run the selected page
pg.run()
