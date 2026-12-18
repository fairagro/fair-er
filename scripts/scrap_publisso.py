"""Publisso research-data DOI list via the Publisso FRL JSON API.

Replaces the legacy version, which fetched a single fixed window
(`from=0&until=200`) without pagination or de-duplication. The API still
serves the same endpoint; this version walks the full `from`/`until`
window, handles `doi` as string or list, and keeps the associated
publication DOIs next to the data DOIs (the RDI store contains both).
"""
import csv

import requests

from doi_list_output import write_doi_list

API = "https://frl.publisso.de/find"
QUERY = "contentType:researchData"
WINDOW = 200
OUT_CSV = "data/rdi_metafiles/PUBLISSO/publisso_dois_current.csv"


def fetch_page(session: requests.Session, offset: int, until: int) -> list[dict]:
    response = session.get(
        API,
        params={"q": QUERY, "from": offset, "until": until, "format": "json"},
        timeout=60,
    )
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict):
        data = data.get("items", [])
    return data


def doi_values(record: dict) -> list[str]:
    value = record.get("doi")
    if not value:
        return []
    if isinstance(value, list):
        return [d for d in value if isinstance(d, str) and d.startswith("10.")]
    return [value] if isinstance(value, str) and value.startswith("10.") else []


DOI_URL_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/")


def doi_from_value(value) -> str | None:
    if isinstance(value, str):
        for prefix in DOI_URL_PREFIXES:
            if value.startswith(prefix):
                return value[len(prefix):]
        if value.startswith("10."):
            return value
    elif isinstance(value, dict):
        doi = value.get("doi")
        if isinstance(doi, list) and doi:
            return doi_from_value(doi[0])
        if isinstance(doi, str):
            return doi_from_value(doi)
        doi = value.get("id")
        if isinstance(doi, str):
            return doi_from_value(doi)
    return None


def publication_dois(record: dict) -> list[str]:
    dois = []
    for entry in record.get("associatedPublication", []):
        doi = doi_from_value(entry)
        if doi:
            dois.append(doi)
    return dois


def first_string(value) -> str:
    if isinstance(value, list):
        return first_string(value[0]) if value else ""
    if isinstance(value, dict):
        return first_string(value.get("prefLabel") or value.get("@id") or "")
    return value or ""


def main():
    session = requests.Session()
    records: list[dict] = []
    offset = 0
    while True:
        page = fetch_page(session, offset, offset + WINDOW)
        if not page:
            break
        records.extend(page)
        if len(page) < WINDOW:
            break
        offset += WINDOW

    seen = set()
    rows = []
    for record in records:
        title = first_string(record.get("title") or record.get("prefLabel"))
        for doi in doi_values(record):
            key = (doi, "data")
            if key not in seen:
                seen.add(key)
                rows.append((doi, "data", title, record))
        for doi in publication_dois(record):
            key = (doi, "associated_publication")
            if key not in seen:
                seen.add(key)
                rows.append((doi, "associated_publication", title, record))

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["doi", "doi_type", "dataset_title", "issued", "license", "institution", "item_id"])
        for doi, doi_type, title, record in rows:
            writer.writerow(
                [
                    doi,
                    doi_type,
                    title,
                    first_string(record.get("issued")),
                    first_string(record.get("license")),
                    first_string(record.get("institution")),
                    first_string(record.get("itemID")),
                ]
            )

    # Data DOIs and their associated publication DOIs: the store holds both.
    write_doi_list("publisso", "PUBLISSO Repository for Life Sciences (ZB MED)",
                   f"PUBLISSO FRL API, {QUERY} (with associated publications)",
                   [doi for doi, _, _, _ in rows])
    data_dois = {d for d, t, _, _ in rows if t == "data"}
    print(f"{len(records)} research-data records, {len(rows)} DOI rows ({len(data_dois)} data DOIs)")
    print(f"wrote {OUT_CSV}")


if __name__ == "__main__":
    main()
