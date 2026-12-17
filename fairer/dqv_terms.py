"""Literal and IRI helpers shared by doi_to_dqv (new runs) and migrate_dqv
(existing data), so both always produce the same form.

Kept free of side effects (no catalog loading, no network) so the
migration can import it without the app's runtime setup.
"""

import hashlib
import re
import unicodedata

from rdflib import Literal, URIRef
from rdflib.namespace import XSD

# Base for publisher/agent nodes derived from a normalised publisher name.
AGENT_BASE = "https://fairagro.net/agent/"

_PLACEHOLDERS = {"", "N/A", "NA", "NONE", "NULL", "UNKNOWN"}

# Language names / ISO 639-2 codes seen in DataCite, Crossref, OpenAlex and
# schema.org inLanguage, mapped to the BCP 47 tag used on literals.
_LANG_ALIASES = {
    "eng": "en", "english": "en", "englisch": "en",
    "deu": "de", "ger": "de", "german": "de", "deutsch": "de",
    "fra": "fr", "fre": "fr", "french": "fr", "français": "fr", "francais": "fr",
    "spa": "es", "spanish": "es", "español": "es", "espanol": "es",
    "ita": "it", "italian": "it",
    "nld": "nl", "dut": "nl", "dutch": "nl",
    "pol": "pl", "polish": "pl",
    "por": "pt", "portuguese": "pt",
}
_BCP47 = re.compile(r"[a-z]{2,3}(-[a-z0-9]{2,8})*")

# Letters that NFKD does not decompose into an ASCII base letter.
_TRANSLIT = str.maketrans({
    "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
    "æ": "ae", "ø": "oe", "å": "aa", "œ": "oe", "ł": "l", "đ": "d", "þ": "th",
})


def is_placeholder(value) -> bool:
    """True for missing values and the fetcher's "N/A" placeholder."""
    return value is None or str(value).strip().upper() in _PLACEHOLDERS


def lang_tag(value):
    """Normalise a metadata language value to a BCP 47 tag, or None.

    None means the language is unknown: the literal is then written
    without a language tag rather than guessing one."""
    if isinstance(value, dict):  # schema.org inLanguage as a Language node
        value = value.get("alternateName") or value.get("name")
    if isinstance(value, (list, tuple)):
        value = value[0] if len(value) == 1 else None
    if is_placeholder(value):
        return None
    v = str(value).strip().lower().replace("_", "-")
    v = _LANG_ALIASES.get(v, v)
    return v if _BCP47.fullmatch(v) else None


def text_literal(text: str, language=None) -> Literal:
    """Literal with a language tag when the language is known, else plain."""
    tag = lang_tag(language)
    return Literal(text, lang=tag) if tag else Literal(text)


def issued_literal(value):
    """Map a published-date string to xsd:gYear / gYearMonth / date.

    Datetimes are truncated to the date part. Returns None when the value
    cannot be interpreted as a date."""
    value = (str(value) if value is not None else "").strip()
    if re.fullmatch(r"\d{4}", value):
        return Literal(value, datatype=XSD.gYear)
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return Literal(value, datatype=XSD.gYearMonth)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", value)
    if m:
        return Literal(m.group(1), datatype=XSD.date)
    return None


def agent_slug(name: str) -> str:
    """ASCII slug of a publisher name; equal names give equal slugs.

    Umlauts are transliterated (ü -> ue) so "Kühn" and "Kuehn" meet, other
    accents are stripped. Names without any Latin letters or digits get a
    short hash instead, so different publishers never share a node."""
    text = unicodedata.normalize("NFKC", name).strip().lower().translate(_TRANSLIT)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if slug:
        return slug
    return "x-" + hashlib.sha1(name.strip().encode("utf-8")).hexdigest()[:12]


def agent_iri(name: str) -> URIRef:
    """Stable IRI for a publisher name so equal names share one node."""
    return URIRef(f"{AGENT_BASE}{agent_slug(name)}")
