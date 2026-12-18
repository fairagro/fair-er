"""BonaRes/ZALF DOI list via the DataCite API.

Replaces the legacy version which parsed a manually saved copy of the
BonaRes repository list page (data/rdi_metafiles/bonares/BonaRes DOIs.htm);
that page is a JavaScript app now, so the list comes from DataCite
instead (the official registration agency for the ZALF DOI prefixes).

Pagination (`page`/`limit`) is not honoured through this network's
DataCite access - every response contains only the first 25 records of
the result set - so the query is sliced on the `created` date
(year -> month -> day) until each slice holds at most 25 records.
Days with more than 25 records (bulk imports) are drained by
iteratively excluding the already-fetched DOIs (`NOT doi:"..."`).
"""
import datetime as dt

import pandas as pd
import requests

from doi_list_output import write_doi_list

API = "https://api.datacite.org/dois"
PREFIXES = {
    "10.20387": "ZALF (BonaRes)",
    "10.4228": "ZALF DK",
}
YEAR_MIN, YEAR_MAX = 2000, 2026
MAX_PER_RESPONSE = 25
OUT_CSV = "data/rdi_metafiles/bonares/bonares_dois_current.csv"

session = requests.Session()


def fetch(query: str) -> dict:
    """Fetch one query, retrying on flaky responses (this network drops
    requests and occasionally returns empty pages for non-empty queries)."""
    last_error = None
    for _ in range(8):
        try:
            response = session.get(API, params={"query": query}, timeout=30)
            response.raise_for_status()
            body = response.json()
            total = body.get("meta", {}).get("total", 0)
            items = body.get("data", [])
            if total == 0 or len(items) == min(total, MAX_PER_RESPONSE):
                return body
        except requests.RequestException as error:
            last_error = error
    raise RuntimeError(
        f"DataCite request kept returning short responses: {query}: {last_error}"
    )


def fetch_day(base: str, day: dt.date) -> list[dict]:
    """Drain a day that holds more than 25 DOIs by excluding known ones."""
    items = []
    excluded = []
    while True:
        query = f"({base}) AND created:[{day} TO {day}]"
        for doi in excluded:
            query += f' AND NOT doi:"{doi}"'
        batch = fetch(query).get("data", [])
        if not batch:
            break
        items.extend(batch)
        excluded.extend(item["attributes"]["doi"] for item in batch)
        if len(batch) < MAX_PER_RESPONSE:
            break
    return items


def slice_query(base: str, start: dt.date, end: dt.date) -> list[dict]:
    """All DataCite records matching the query `base`, created start..end.

    Also used by the other DataCite-based scrapers (e!DAL, Edaphobase, DWD).
    """
    for _ in range(3):
        query = f"({base}) AND created:[{start} TO {end}]"
        body = fetch(query)
        total = body.get("meta", {}).get("total", 0)
        items = body.get("data", [])
        if total <= MAX_PER_RESPONSE:
            return items
        if start == end:
            return fetch_day(base, start)
        middle = start + (end - start) // 2
        left = slice_query(base, start, middle)
        right = slice_query(base, middle + dt.timedelta(days=1), end)
        if len(left) + len(right) == total:
            return left + right
    raise RuntimeError(
        f"slice {start}..{end} ({base}) never reconciled its {total} DOIs"
    )


def slice_dois(prefix: str, start: dt.date, end: dt.date) -> list[dict]:
    """All DataCite records of one DOI prefix, created start..end."""
    return slice_query(f"prefix:{prefix}", start, end)


def to_row(prefix: str, item: dict) -> dict:
    attrs = item["attributes"]
    types = attrs.get("types") or {}
    # Some records (e.g. DWD) carry date entries without a "date" value.
    dates = {d.get("dateType"): d.get("date") for d in attrs.get("dates") or []}
    titles = attrs.get("titles") or []
    return {
        "prefix": prefix,
        "doi": attrs.get("doi"),
        "title": titles[0]["title"] if titles else "",
        "created": attrs.get("created", "").split("T")[0],
        "publication_year": attrs.get("publicationYear"),
        "issued": dates.get("Issued"),
        "available": dates.get("Available"),
        "resource_type": types.get("resourceTypeGeneral"),
        "state": attrs.get("state"),
        "url": attrs.get("url"),
    }


def main():
    rows = []
    for prefix in PREFIXES:
        found = slice_dois(prefix, dt.date(YEAR_MIN, 1, 1), dt.date(YEAR_MAX, 12, 31))
        rows.extend(to_row(prefix, item) for item in found)
        print(f"{prefix}: {len(found)} DOIs ({PREFIXES[prefix]})")
    df = pd.DataFrame(rows)
    df = df.dropna(subset=["doi"]).drop_duplicates(subset=["doi"]).sort_values("doi")
    df = df.reset_index(drop=True)
    df.to_csv(OUT_CSV, index=False)
    write_doi_list("bonares", "BonaRes (ZALF)",
                   "DataCite API, prefixes " + " and ".join(PREFIXES), df["doi"])
    print(f"wrote {len(df)} unique DOIs to {OUT_CSV}")


if __name__ == "__main__":
    main()
