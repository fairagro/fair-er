"""OpenAgrar research-data DOI list via its Solr API.

Replaces the legacy version, which fetched a single 300-row page
without pagination. The catalog endpoint is the same Solr select
API; this version walks `start`/`rows` until `numFound` is covered.

openagrar.de sits behind a bot-protection wall (proof-of-work + an
interactive click check). The PoW is solved automatically (waf_pow);
the click check is a human gate - pass it once in a real browser and
hand the session cookie to this script via --cookie.
"""
import argparse
import csv

import waf_pow

SOLR_URL = "https://www.openagrar.de/servlets/solr/select"
QUERY = 'category.top:"mir_genres:research_data" AND objectType:mods AND category.top:"state:published"'
ROWS = 200
OUT_CSV = "data/rdi_metafiles/OpenAgrar/openagrar_dois_current.csv"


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
