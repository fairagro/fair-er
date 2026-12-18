"""Thuenen Institute literature DOI list.

The "Literatur des Thuenen-Instituts" search is the OpenAgrar catalog
filtered by institute, so this harvests OpenAgrar's Thuenen set.

Harvested through OpenAgrar's public OAI-PMH interface
(https://www.openagrar.de/servlets/OAIDataProvider), which is meant for
machine access, instead of the web catalog search.
"""
import argparse
import csv
import time
import xml.etree.ElementTree as ET

import requests

from doi_list_output import write_doi_list

OAI_URL = "https://www.openagrar.de/servlets/OAIDataProvider"
OAI_SET = "institute:ti"
OUT_CSV = "data/thuenen/thuenen_dois_current.csv"
USER_AGENT = "fair-er DOI list harvester (https://github.com/fairagro/fair-er)"
PAUSE_SECONDS = 0.5

NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "mods": "http://www.loc.gov/mods/v3",
}
OAI_ID_PREFIX = "oai:www.openagrar.de:"


def normalize_doi(value: str) -> str | None:
    value = value.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "http://dx.doi.org/", "doi:"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
    return value if value.startswith("10.") else None


def harvest(session: requests.Session):
    """Yield (doi, openagrar_id) for every record in OAI_SET."""
    params = {"verb": "ListRecords", "metadataPrefix": "mods", "set": OAI_SET}
    page = 0
    while True:
        response = session.get(OAI_URL, params=params, timeout=120)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        error = root.find("oai:error", NS)
        if error is not None:
            if error.get("code") == "noRecordsMatch":
                return
            raise RuntimeError(f"OAI-PMH error {error.get('code')}: {error.text}")

        page += 1
        records = root.findall("oai:ListRecords/oai:record", NS)
        for record in records:
            header_id = record.findtext("oai:header/oai:identifier", "", NS)
            openagrar_id = header_id.removeprefix(OAI_ID_PREFIX)
            # Only the record's own DOI: identifiers of related items
            # (journal, series, cited data) sit inside mods:relatedItem.
            for identifier in record.findall("oai:metadata/mods:mods/mods:identifier[@type='doi']", NS):
                doi = normalize_doi(identifier.text or "")
                if doi:
                    yield doi, openagrar_id

        token = root.find("oai:ListRecords/oai:resumptionToken", NS)
        total = token.get("completeListSize") if token is not None else None
        print(f"page {page}: {len(records)} records" + (f" (of {total})" if total else ""))
        if token is None or not (token.text or "").strip():
            return
        params = {"verb": "ListRecords", "resumptionToken": token.text.strip()}
        time.sleep(PAUSE_SECONDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=OUT_CSV, help=f"output CSV (default: {OUT_CSV})")
    args = parser.parse_args()

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    dois: dict[str, str] = {}
    for doi, openagrar_id in harvest(session):
        dois.setdefault(doi, openagrar_id)

    with open(args.out, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["doi", "openagrar_id"])
        for doi in sorted(dois):
            writer.writerow([doi, dois[doi]])

    write_doi_list("thuenen", "National Soil & Forest Inventories (Thünen)",
                   f"OpenAgrar OAI-PMH, set {OAI_SET} (Thünen literature)", dois)
    print(f"{len(dois)} unique DOIs written to {args.out}")


if __name__ == "__main__":
    main()
