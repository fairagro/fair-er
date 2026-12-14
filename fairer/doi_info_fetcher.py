import html
import re

import requests

from fairer.rdf_utils import normalize_doi_input


def _default(doi: str) -> dict:
    return {
        "title": "N/A",
        "authors": "N/A",
        "published_date": "N/A",
        "publisher": "N/A",
        "doi": doi,
        "resource_type": "N/A",
        "description": "N/A",
        "subjects": "N/A",
        "language": "N/A",
        "funding_references": "N/A",
    }


def _inverted_index_to_text(inv: dict | None) -> str:
    """OpenAlex abstracts are stored as word -> [positions]; rebuild the text."""
    if not inv:
        return "N/A"
    pairs = sorted((pos, word) for word, positions in inv.items() for pos in (positions or []))
    return " ".join(word for _, word in pairs) or "N/A"


def _looks_mojibake(s: str) -> bool:
    """Detect UTF-8 bytes that were decoded as cp1252/latin-1 (e.g. 'â€“', 'Ã¼')."""
    if any(0x80 <= ord(c) < 0xA0 for c in s):
        return True
    return any(m in s for m in ("\u00c3", "\u00c2", "\u00e2", "\u00cf"))


def _repair_mojibake(s: str) -> str:
    """Undo one or more layers of UTF-8-as-cp1252/latin-1 misdecoding.

    Returns the original string unchanged when no layer is undoable, so
    legitimate text (e.g. French 'â', Portuguese 'Ã') is never altered.
    """
    if not s or s == "N/A":
        return s
    for _ in range(5):
        if not _looks_mojibake(s):
            break
        cand = None
        for codec in ("cp1252", "latin-1"):
            try:
                cand = s.encode(codec).decode("utf-8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        if cand is None:
            break
        s = cand
    return s if not _looks_mojibake(s) else s


def _clean(text: str | None) -> str:
    """Strip a fetched text value and undo any encoding mojibake."""
    if not text:
        return "N/A"
    return _repair_mojibake(text.strip()) or "N/A"


def _decode_html(content: bytes, declared: str | None) -> str:
    """Decode an HTML page without trusting the declared charset.

    HTML5 defaults to UTF-8, but many older sites (e.g. university
    repositories) serve UTF-8 bytes while declaring ISO-8859-1; decoding
    those as declared produces mojibake ('â€“' instead of '–').
    """
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return content.decode(declared or "latin-1")
        except LookupError:
            return content.decode("latin-1")


def _from_datacite(doi: str) -> dict | None:
    try:
        response = requests.get(f"https://api.datacite.org/dois/{doi}", timeout=30)
    except requests.RequestException as e:
        print(f"DataCite lookup failed for {doi}: {type(e).__name__}")
        return None
    if response.status_code != 200:
        return None
    data = response.json().get("data", {}).get("attributes", {})
    titles = data.get("titles") or []
    descriptions = data.get("descriptions") or []
    creators = data.get("creators") or []
    subjects = data.get("subjects") or []
    funding = data.get("fundingReferences") or []
    types = data.get("types") or {}
    return {
        "title": _clean(titles[0].get("title")) if titles else "N/A",
        "authors": _clean(", ".join([c.get("name", "N/A") for c in creators])),
        "published_date": data.get("publicationYear") or "N/A",
        "publisher": data.get("publisher") or "N/A",
        "doi": data.get("doi") or doi,
        "resource_type": types.get("resourceTypeGeneral") or "N/A",
        "description": descriptions[0].get("description", "N/A") if descriptions else "N/A",
        "subjects": ", ".join([s.get("subject", "N/A") for s in subjects]) or "N/A",
        "language": data.get("language") or "N/A",
        "funding_references": ", ".join([f.get("funderName", "N/A") for f in funding]) or "N/A",
    }


def _from_crossref(doi: str) -> dict | None:
    try:
        response = requests.get(f"https://api.crossref.org/works/{doi}", timeout=30)
    except requests.RequestException as e:
        print(f"Crossref lookup failed for {doi}: {type(e).__name__}")
        return None
    if response.status_code != 200:
        return None
    m = response.json().get("message", {})
    authors = []
    for a in m.get("author") or []:
        name = " ".join(p for p in (a.get("given"), a.get("family")) if p)
        if name:
            authors.append(name)
    issued = ((m.get("issued") or {}).get("date-parts") or [[0]])[0]
    abstract = m.get("abstract") or "N/A"
    if abstract != "N/A":
        abstract = re.sub(r"<[^>]+>", "", abstract)  # strip JATS markup
    title = (m.get("title") or ["N/A"])[0]
    title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title)).strip()  # strip JATS + collapse whitespace
    return {
        "title": _clean(title),
        "authors": _clean(", ".join(authors)),
        "published_date": str(issued[0]) if issued and issued[0] else "N/A",
        "publisher": m.get("publisher") or "N/A",
        "doi": m.get("DOI") or doi,
        "resource_type": m.get("type") or "N/A",
        "description": abstract or "N/A",
        "subjects": ", ".join(m.get("subject") or []) or "N/A",
        "language": m.get("language") or "N/A",
        "funding_references": ", ".join(
            [f.get("name", "N/A") for f in m.get("funder") or []]) or "N/A",
    }


def _from_openalex(doi: str) -> dict | None:
    try:
        response = requests.get(f"https://api.openalex.org/works/doi:{doi}", timeout=30)
    except requests.RequestException as e:
        print(f"OpenAlex lookup failed for {doi}: {type(e).__name__}")
        return None
    if response.status_code != 200:
        return None
    w = response.json()
    authors = [a["author"]["display_name"] for a in w.get("authorships") or []
               if a.get("author", {}).get("display_name")]
    source = (w.get("primary_location") or {}).get("source") or {}
    return {
        "title": _clean(w.get("title") or w.get("display_name")),
        "authors": _clean(", ".join(authors)),
        "published_date": str(w["publication_year"]) if w.get("publication_year") else "N/A",
        "publisher": source.get("display_name", "N/A"),
        "doi": (w.get("doi") or f"https://doi.org/{doi}").replace("https://doi.org/", ""),
        "resource_type": w.get("type", "N/A"),
        "description": _inverted_index_to_text(w.get("abstract_inverted_index")),
        "subjects": ", ".join(c.get("display_name", "") for c in (w.get("concepts") or [])[:10]) or "N/A",
        "language": w.get("language") or "N/A",
        "funding_references": ", ".join(
            [f["funder"]["display_name"] for f in w.get("funding") or []
             if f.get("funder", {}).get("display_name")]) or "N/A",
    }


def _meta(html_text: str, name: str) -> str | None:
    """First <meta name/property=...> content value, unescaped."""
    m = re.search(
        rf'<meta\s+(?:name|property)="{re.escape(name)}"\s+content="([^"]*)"',
        html_text, re.IGNORECASE)
    return html.unescape(m.group(1)).strip() if m else None


def _from_landing_page(doi: str) -> dict | None:
    """Last resort: follow the DOI redirect and read meta tags / <title>."""
    try:
        response = requests.get(f"https://doi.org/{doi}", allow_redirects=True, timeout=30)
    except requests.RequestException as e:
        print(f"Landing page fetch failed for {doi}: {type(e).__name__}")
        return None
    if response.status_code != 200:
        return None
    text = _decode_html(response.content, response.encoding)[:500_000]
    title = (_meta(text, "citation_title")
             or _meta(text, "og:title")
             or (re.search(r"<title[^>]*>([^<]*)</title>", text, re.IGNORECASE)
                  and html.unescape(re.search(r"<title[^>]*>([^<]*)</title>", text, re.IGNORECASE).group(1)).strip())
             or "N/A")
    title = _clean(title)
    if title == "N/A" or title.lower().startswith(("security", "captcha", "just a moment")):
        print(f"Landing page for {doi} has no usable title ({title[:40]!r})")
        return None
    authors = ", ".join(
        html.unescape(a).strip()
        for a in re.findall(
            r'<meta\s+name="citation_author"\s+content="([^"]*)"', text, re.IGNORECASE)
        if a)
    authors = _clean(authors)
    return {
        "title": title,
        "authors": authors or "N/A",
        "published_date": _meta(text, "citation_publication_date")
                          or _meta(text, "citation_online_date") or "N/A",
        "publisher": _meta(text, "citation_publisher") or "N/A",
        "doi": doi,
        "resource_type": "N/A",
        "description": "N/A",
        "subjects": "N/A",
        "language": "N/A",
        "funding_references": "N/A",
    }


def get_datacite_doi_info(doi: str) -> dict:
    """Fetch dataset metadata for a DOI.

    Fallback chain: DataCite -> Crossref -> OpenAlex -> landing-page meta
    tags. The first source that yields a real title wins; otherwise all
    "N/A" values are returned (same shape as before).
    """
    doi = normalize_doi_input(doi)
    # If it's a plain URL (not a DOI), fetch metadata from the JSON-LD directly
    if doi.startswith("http://") or doi.startswith("https://"):
        import urllib.request, json
        with urllib.request.urlopen(doi) as response:
            jsonld = json.loads(response.read().decode())
        return {
            "title": _clean(jsonld.get("name")),
            "authors": _clean(", ".join([a.get("name", "N/A") for a in jsonld.get("author", [])])),
            "published_date": jsonld.get("datePublished", "N/A"),
            "publisher": jsonld.get("publisher", {}).get("name", "N/A"),
            "doi": doi,
            "resource_type": jsonld.get("encodingFormat", "N/A"),
            "description": (jsonld.get("description", ["N/A"])[0] if isinstance(jsonld.get("description"), list)
                            else jsonld.get("description", "N/A")),
            "subjects": ", ".join([k.get("name", "N/A") for k in jsonld.get("keywords", [])]) or "N/A",
            "language": jsonld.get("inLanguage", "N/A"),
            "funding_references": "N/A"
        }

    for source, fetch in (("DataCite", _from_datacite),
                          ("Crossref", _from_crossref),
                          ("OpenAlex", _from_openalex),
                          ("landing page", _from_landing_page)):
        info = fetch(doi)
        if info and info.get("title", "N/A") != "N/A":
            if source != "DataCite":
                print(f"Using {source} metadata for {doi} (title: {info['title'][:60]!r})")
            return info

    print(f"No information found for DOI: {doi} (DataCite, Crossref, OpenAlex, landing page). "
          f"Returning default 'N/A' values.")
    return _default(doi)


def print_doi_info(doi_info):
    if doi_info:
        print("DOI Information:")
        print(f"  Title: {doi_info.get('title', 'No title found')}")
        print(f"  Authors: {doi_info.get('authors', 'N/A')}")
        print(f"  Published Date: {doi_info.get('published_date', 'N/A')}")
        print(f"  Publisher: {doi_info.get('publisher', 'N/A')}")
        print(f"  DOI: {doi_info.get('doi', 'N/A')}")
        print(f"  Resource Type: {doi_info.get('resource_type', 'N/A')}")
        print(f"  Description: {doi_info.get('description', 'N/A')}")
        print(f"  Subjects: {doi_info.get('subjects', 'N/A')}")
        print(f"  Language: {doi_info.get('language', 'N/A')}")
        print(f"  Funding References: {doi_info.get('funding_references', 'N/A')}")
    else:
        print("No information found.")
