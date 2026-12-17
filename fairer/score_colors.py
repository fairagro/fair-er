"""App-wide color concept for scores and services.

Score values use traffic-light colors (FAIRagro green = 1.0 / pass,
yellow = partial, red = 0.0 / fail); services get distinct colors that are
not traffic-light colors; dimensions are deliberately uncolored (neutral
gray structure).
"""

import pandas as pd

from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER

SCORE_GREEN = "#6ABF5C"
SCORE_YELLOW = "#f5d547"
SCORE_RED = "#e45756"
# Blue and purple read too alike at small sizes, so Champion is brown.
SERVICE_COLORS = {FAIR_CHECKER: "#4c78a8", FAIR_CHAMPION: "#9c6612", F_UJI: "#17becf"}


def score_color_hex(value: float) -> str:
    """Traffic-light color for a 0-1 score: green = pass, red = fail."""
    v = 0.0 if pd.isna(value) else min(max(float(value), 0.0), 1.0)
    if v >= 0.999:
        return SCORE_GREEN
    if v <= 0.001:
        return SCORE_RED
    return SCORE_YELLOW
