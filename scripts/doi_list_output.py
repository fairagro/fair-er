"""Shared output of the RDI scrapers: one JSON file per RDI with all DOIs found.

Every scraper writes, next to its detailed CSV, a file
data/dois/<rdi>.json in the same shape, so the DOI lists of all RDIs can be
fed back into the evaluation the same way:

    {
      "rdi": "BonaRes (ZALF)",          # display name as in fairer/rdi_scores.py
      "source": "DataCite API, prefixes 10.20387 and 10.4228",
      "harvested_at": "2026-12-18T15:04:05+00:00",
      "count": 1339,
      "dois": ["10.20387/bonares-0123-4567", ...]   # bare DOIs, sorted, unique
    }

DOIs keep the spelling of the source: the store uses the DOI as part of the
dataset IRI, so changing the case would create a second entry. Duplicates
that differ only in case are dropped (DOIs are case-insensitive).
"""
import datetime as dt
import json
import os

OUT_DIR = os.path.join("data", "dois")


def normalize_doi(value: str) -> str | None:
    """Bare DOI ("10.xxxx/..."), or None if it is not a DOI."""
    value = (value or "").strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/",
                   "http://dx.doi.org/", "doi:"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
            break
    value = value.strip()
    return value if value.startswith("10.") and "/" in value else None


def write_doi_list(slug: str, rdi: str, source: str, dois, out_dir: str = OUT_DIR) -> str:
    """Write data/dois/<slug>.json and return its path."""
    by_key: dict[str, str] = {}
    for doi in (normalize_doi(x) for x in dois):
        if doi:
            by_key.setdefault(doi.lower(), doi)
    unique = sorted(by_key.values(), key=str.lower)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{slug}.json")
    payload = {
        "rdi": rdi,
        "source": source,
        "harvested_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "count": len(unique),
        "dois": unique,
    }
    with open(path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(f"wrote {len(unique)} DOIs to {path}")
    return path
