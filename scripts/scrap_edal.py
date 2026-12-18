"""e!DAL-PGP (IPK) DOI list via the DataCite API.

e!DAL registers all its DOIs under the IPK prefix 10.5447 at DataCite, so
the list comes from DataCite (same approach as scrap_bonares.py, whose
date-slicing works around DataCite's missing pagination on this network).
The repository sitemap (https://doi.ipk-gatersleben.de/sitemap.xml) lists
the same records, but only by internal ID and with a crawl delay of 1 s
per page, so DataCite is both faster and lighter on the repository.

Writes data/rdi_metafiles/e!DAL-PGP/edal_dois_current.csv (with titles and
dates) and data/dois/edal.json (the plain DOI list).
"""
import datetime as dt
import os

import pandas as pd

from doi_list_output import write_doi_list
from scrap_bonares import slice_dois, to_row

PREFIX = "10.5447"
YEAR_MIN, YEAR_MAX = 2000, dt.date.today().year
OUT_CSV = "data/rdi_metafiles/e!DAL-PGP/edal_dois_current.csv"


def main():
    found = slice_dois(PREFIX, dt.date(YEAR_MIN, 1, 1), dt.date(YEAR_MAX, 12, 31))
    print(f"{PREFIX}: {len(found)} DOIs (IPK e!DAL-PGP)")
    df = pd.DataFrame([to_row(PREFIX, item) for item in found])
    df = df.dropna(subset=["doi"]).drop_duplicates(subset=["doi"]).sort_values("doi")
    df = df.reset_index(drop=True)
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    df.to_csv(OUT_CSV, index=False)
    print(f"wrote {len(df)} unique DOIs to {OUT_CSV}")
    write_doi_list("edal", "e!DAL-PGP (IPK)", f"DataCite API, prefix {PREFIX}", df["doi"])


if __name__ == "__main__":
    main()
