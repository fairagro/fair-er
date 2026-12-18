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


def fetch_day(prefix: str, day: dt.date) -> list[dict]:
    """Drain a day that holds more than 25 DOIs by excluding known ones."""
    items = []
    excluded = []
    while True:
        query = f"prefix:{prefix} AND created:[{day} TO {day}]"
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


def slice_dois(prefix: str, start: dt.date, end: dt.date) -> list[dict]:
    for _ in range(3):
        query = f"prefix:{prefix} AND created:[{start} TO {end}]"
        body = fetch(query)
        total = body.get("meta", {}).get("total", 0)
        items = body.get("data", [])
        if total <= MAX_PER_RESPONSE:
            return items
        if start == end:
            return fetch_day(prefix, start)
        middle = start + (end - start) // 2
        left = slice_dois(prefix, start, middle)
        right = slice_dois(prefix, middle + dt.timedelta(days=1), end)
        if len(left) + len(right) == total:
            return left + right
    raise RuntimeError(
        f"slice {start}..{end} (prefix {prefix}) never reconciled its {total} DOIs"
    )


def to_row(prefix: str, item: dict) -> dict:
    attrs = item["attributes"]
    dates = {d["dateType"]: d["date"] for d in attrs.get("dates", [])}
    titles = attrs.get("titles") or []
    return {
        "prefix": prefix,
        "doi": attrs.get("doi"),
        "title": titles[0]["title"] if titles else "",
        "created": attrs.get("created", "").split("T")[0],
        "publication_year": attrs.get("publicationYear"),
        "issued": dates.get("Issued"),
        "available": dates.get("Available"),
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
