"""Edaphobase (SGN) DOI list via the DataCite API.

Edaphobase publishes its datasets through GBIF, which registers the DOIs
(prefix 10.15468) at DataCite with "Edaphobase" as publisher. The DOIs
therefore resolve to GBIF dataset pages.

Uses the date slicing of scrap_bonares.py (DataCite's pagination is not
honoured on this network). Writes data/rdi_metafiles/Edaphobase/edaphobase_dois_current.csv (with titles, dates and
resource types) and data/dois/edaphobase.json (the plain DOI list).
"""
import datetime as dt
import os

import pandas as pd

from doi_list_output import write_doi_list
from scrap_bonares import slice_query, to_row

QUERY = 'publisher.name:"Edaphobase"'
YEAR_MIN, YEAR_MAX = 2000, dt.date.today().year
OUT_CSV = "data/rdi_metafiles/Edaphobase/edaphobase_dois_current.csv"


def main():
    found = slice_query(QUERY, dt.date(YEAR_MIN, 1, 1), dt.date(YEAR_MAX, 12, 31))
    print(f"{QUERY}: {len(found)} DOIs")
    df = pd.DataFrame([to_row(item["attributes"]["doi"].split("/")[0], item) for item in found])
    df = df.dropna(subset=["doi"]).drop_duplicates(subset=["doi"]).sort_values("doi")
    df = df.reset_index(drop=True)
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    df.to_csv(OUT_CSV, index=False)
    print(f"wrote {len(df)} unique DOIs to {OUT_CSV}")
    print(df["resource_type"].value_counts(dropna=False).to_string())
    write_doi_list("edaphobase", "Edaphobase (SGN)", f"DataCite API, query {QUERY}", df["doi"])


if __name__ == "__main__":
    main()
