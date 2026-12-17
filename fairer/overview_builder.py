"""
Deterministic overview of a FAIR assessment.

Takes the RDF graph produced by create_dqv_representation() and returns a plain
dict (no Streamlit dependency) with:

  headline    one-paragraph summary
  tools       per tool: overall + per-dimension averages
  priorities  FAIR principles that need work, ranked
  details     per tool: every check with status and prepared text
  unmapped    metrics found in the graph without a prepared text

Same scores in -> same text out. All wording lives in recommendations.py.
"""

from collections import defaultdict
from statistics import mean
import re

from rdflib import Graph, Namespace
from rdflib.namespace import DCAT, DCTERMS, PROV, RDF

from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER
from fairer.object_types import DATASET_ONLY_TOOLS, OTHER, object_kind

from fairer.recommendations import (
    DIMENSION_BY_LETTER,
    PRINCIPLE_ORDER,
    PRINCIPLES,
    RECOMMENDATIONS,
)

DQV = Namespace("http://www.w3.org/ns/dqv#")

TOOL_BY_AGENT = {
    "FAIRChampion": "Champion",
    "FUJIAutomatedFAIRDataAssessmentTool": "F-UJI",
    "FAIRChecker": "FC",
}
TOOL_BY_PREFIX = (("Champion-", "Champion"), ("FsF-", "F-UJI"), ("FC-", "FC"))
TOOL_ORDER = ["Champion", "F-UJI", "FC"]
TOOL_DISPLAY = {"Champion": FAIR_CHAMPION, "F-UJI": F_UJI, "FC": FAIR_CHECKER}

_FUJI_SUBTEST = re.compile(r"-\d+[a-c]?$")  # FsF-...Metric-1, -1a, -2b ...

PASS_AT = 0.999
FAIL_AT = 0.001


def _local(uri) -> str:
    return str(uri).split("#")[-1].rstrip("/").split("/")[-1]


def _tool_for(agent, metric_local: str):
    if agent is not None:
        tool = TOOL_BY_AGENT.get(_local(agent))
        if tool:
            return tool
    for prefix, tool in TOOL_BY_PREFIX:
        if metric_local.startswith(prefix):
            return tool
    return None


def _status(score: float) -> str:
    if score >= PASS_AT:
        return "pass"
    if score <= FAIL_AT:
        return "fail"
    return "partial"


def _text(rec: dict, status: str) -> str:
    if status == "pass":
        return rec["ok"]
    if status == "partial":
        return rec["partial"] or ("Partly met. " + rec["fail"])
    return rec["fail"]


def _principle_sort_key(principle: str) -> int:
    return PRINCIPLE_ORDER.index(principle) if principle in PRINCIPLE_ORDER else len(PRINCIPLE_ORDER)


def _collect(graph: Graph):
    """Group measurements by (tool, metric key); sub-tests of one F-UJI metric are averaged."""
    values = defaultdict(list)
    unmapped = set()

    for m in graph.subjects(RDF.type, DQV.QualityMeasurement):
        metric = graph.value(m, DQV.isMeasurementOf)
        raw = graph.value(m, DQV.value)
        if metric is None or raw is None:
            continue
        metric_local = _local(metric)
        tool = _tool_for(graph.value(m, PROV.wasAttributedTo), metric_local)
        if tool is None:
            unmapped.add(metric_local)
            continue
        key = _FUJI_SUBTEST.sub("", metric_local) if tool == "F-UJI" else metric_local
        try:
            score = max(0.0, min(1.0, float(raw)))
        except (TypeError, ValueError):
            continue
        values[(tool, key)].append(score)

    return values, unmapped


def build_overview(graph: Graph) -> dict:
    values, unmapped = _collect(graph)

    entries = []  # one per (tool, metric)
    for (tool, key), scores in values.items():
        rec = RECOMMENDATIONS.get(key)
        if rec is None:
            unmapped.add(key)
            continue
        score = mean(scores)
        status = _status(score)
        principle = rec["principle"]
        entries.append({
            "tool": tool,
            "key": key,
            "label": rec["label"],
            "principle": principle,
            "dimension": DIMENSION_BY_LETTER[principle[0]],
            "score": round(score, 3),
            "status": status,
            "text": _text(rec, status),
        })

    entries.sort(key=lambda e: (TOOL_ORDER.index(e["tool"]), _principle_sort_key(e["principle"]), e["label"]))
    tools_present = [t for t in TOOL_ORDER if any(e["tool"] == t for e in entries)]

    # Dataset-only services on a non-dataset object: shown, but not counted
    # in the headline, the overall score or the priorities.
    object_type = next(
        (str(t) for d in graph.subjects(RDF.type, DCAT.Dataset)
         for t in graph.objects(d, DCTERMS.type)), None)
    not_applicable = (
        [t for t in tools_present if t in DATASET_ONLY_TOOLS]
        if object_kind(object_type) == OTHER else []
    )
    if len(not_applicable) == len(tools_present):
        not_applicable = []  # nothing else ran: report what there is
    counted = [e for e in entries if e["tool"] not in not_applicable]
    tools_counted = [t for t in tools_present if t not in not_applicable]

    # ---- per-tool dimension averages ----------------------------------------
    tools = {}
    for tool in tools_present:
        mine = [e for e in entries if e["tool"] == tool]
        dims = defaultdict(list)
        for e in mine:
            dims[e["dimension"]].append(e["score"])
        tools[tool] = {
            "overall": round(mean(e["score"] for e in mine), 3),
            "dimensions": {d: round(mean(s), 3) for d, s in dims.items()},
            "counts": {s: sum(1 for e in mine if e["status"] == s) for s in ("pass", "partial", "fail")},
            "applicable": tool not in not_applicable,
        }

    # ---- headline -------------------------------------------------------------
    headline = _headline(counted, {t: v for t, v in tools.items() if t in tools_counted})

    # ---- priorities -----------------------------------------------------------
    priorities = _priorities(counted, tools_counted)

    details = {t: [e for e in entries if e["tool"] == t] for t in tools_present}

    return {
        "headline": headline,
        "tools": tools,
        "priorities": priorities,
        "details": details,
        "object_type": object_type,
        "unmapped": sorted(unmapped),
    }


def _headline(entries: list, tools: dict) -> str:
    if not entries:
        return "No assessment results were found, so no overview could be created."

    n_tools = len(tools)
    passed = sum(1 for e in entries if e["status"] == "pass")
    partial = sum(1 for e in entries if e["status"] == "partial")
    failed = sum(1 for e in entries if e["status"] == "fail")
    overall = mean(t["overall"] for t in tools.values())

    # dimension score = mean of the tools' dimension averages
    per_dim = defaultdict(list)
    for t in tools.values():
        for d, s in t["dimensions"].items():
            per_dim[d].append(s)
    dim_scores = {d: mean(s) for d, s in per_dim.items()}
    best = max(dim_scores, key=dim_scores.get)
    worst = min(dim_scores, key=dim_scores.get)

    tool_part = f"{n_tools} assessment tool{'s' if n_tools != 1 else ''} ({', '.join(TOOL_DISPLAY.get(t, t) for t in tools)})"
    text = (
        f"Across {tool_part}, the publication reaches an average score of {overall:.2f} (0–1) over {len(entries)} checks: "
        f"{passed} fully met, {partial} partly met, {failed} not met."
    )
    if len(dim_scores) > 1 and best != worst:
        text += (
            f" The strongest dimension is {best} ({dim_scores[best]:.2f}), "
            f"the weakest is {worst} ({dim_scores[worst]:.2f})."
        )
    return text


def _priorities(entries: list, tools_present: list) -> list:
    by_principle = defaultdict(list)
    for e in entries:
        by_principle[e["principle"]].append(e)

    result = []
    for principle, items in by_principle.items():
        open_items = [e for e in items if e["status"] != "pass"]
        if not open_items:
            continue

        checking = sorted({e["tool"] for e in items}, key=TOOL_ORDER.index)
        flagging = sorted({e["tool"] for e in open_items}, key=TOOL_ORDER.index)

        # shortfall per tool = mean(1 - score) over that tool's checks for this principle
        tool_shortfall = {
            t: mean(1 - e["score"] for e in items if e["tool"] == t) for t in checking
        }
        severity = mean(tool_shortfall.values())

        title, advice = PRINCIPLES[principle]
        result.append({
            "principle": principle,
            "title": title,
            "advice": advice,
            "dimension": DIMENSION_BY_LETTER[principle[0]],
            "severity": round(severity, 3),
            "level": "high" if severity >= 0.75 else "medium" if severity >= 0.4 else "low",
            "tools_checking": checking,
            "tools_flagging": flagging,
            "items": sorted(open_items, key=lambda e: (e["score"], TOOL_ORDER.index(e["tool"]))),
        })

    result.sort(key=lambda p: (-p["severity"], -len(p["tools_flagging"]), _principle_sort_key(p["principle"])))
    return result
