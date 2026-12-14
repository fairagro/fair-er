"""Thuenen Institute literature DOI list via the OpenAgrar Solr API.

The Thuenen site no longer maintains its own result pages: the
"Literatur des Thuenen-Instituts" search is just the OpenAgrar
catalog filtered by institute (mir_institutes:ti), so this scraper
queries that Solr filter instead of walking the old 1051 HTML pages.

As for OpenAgrar itself, the catalog sits behind a bot-protection
wall (proof-of-work + interactive click check); pass the click check
once in a real browser and provide the session cookie via --cookie.
"""
import argparse
import csv

import waf_pow

SOLR_URL = "https://www.openagrar.de/servlets/solr/select"
QUERY = '+objectType:"mods" +(state:"published" createdby:"guest") +category:"mir_institutes:ti"'
ROWS = 200
OUT_CSV = "data/thuenen/thuenen_dois_current.csv"


def fetch_page(session, start: int) -> dict:
    response = waf_pow.get(
        session,
        SOLR_URL,
        params={
            "core": "main",
            "q": QUERY,
            "rows": ROWS,
            "start": start,
            "fl": "id,mods.identifier",
            "wt": "json",
        },
    )
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cookie", help="session cookie string from a browser that passed the click check")
    args = parser.parse_args()

    session = waf_pow.make_session(args.cookie)
    dois: dict[str, str] = {}
    start = 0
    while True:
        body = fetch_page(session, start)
        found = body["response"]["numFound"]
        docs = body["response"]["docs"]
        if not docs:
            break
        for doc in docs:
            identifiers = doc.get("mods.identifier", [])
            if isinstance(identifiers, str):
                identifiers = [identifiers]
            for identifier in identifiers:
                if isinstance(identifier, str) and identifier.startswith("10."):
                    dois.setdefault(identifier, doc.get("id", ""))
        print(f"start={start}: {len(docs)} docs ({start + len(docs)}/{found})")
        if start + ROWS >= found:
            break
        start += ROWS

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["doi", "openagrar_id"])
        for doi in sorted(dois):
            writer.writerow([doi, dois[doi]])

    print(f"{len(dois)} unique DOIs written to {OUT_CSV}")


if __name__ == "__main__":
    main()
