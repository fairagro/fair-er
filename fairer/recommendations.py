"""
Prepared, deterministic texts for the FAIR assessment overview.

Edit the texts here; no other code needs to change.

Keys:
  - Champion and FC: local name of the metric URI (e.g. "Champion-LicenseStrong")
  - F-UJI:           local name of the metric URI WITHOUT the trailing sub-test suffix
                     (e.g. "FsF-GloballyUniqueIdentifierMetric" for ...-1 and ...-2)

Each entry has:
  principle  FAIR principle the metric belongs to (see PRINCIPLES)
  label      short human-readable name
  ok         text if the check is fully met
  fail       text if the check is not met (should say what to do)
  partial    optional text if the check is only partly met (score between 0 and 1)
"""

PRINCIPLE_ORDER = ["F1", "F2", "F3", "F4", "A1", "A2", "I1", "I2", "I3", "R1", "R1.1", "R1.2", "R1.3"]

DIMENSION_BY_LETTER = {
    "F": "Findability",
    "A": "Accessibility",
    "I": "Interoperability",
    "R": "Reusability",
}

# title + one combined recommendation per FAIR principle
PRINCIPLES = {
    "F1": (
        "Persistent, globally unique identifiers",
        "Register a persistent identifier (ideally a DOI) for the dataset and make sure the metadata "
        "record itself can be addressed by a resolvable identifier as well.",
    ),
    "F2": (
        "Rich, structured descriptive metadata",
        "Publish descriptive metadata (title, creators, publisher, publication date, description, keywords) "
        "in a structured, machine-readable form, for example as JSON-LD embedded in the landing page.",
    ),
    "F3": (
        "Data identifier included in the metadata",
        "Name the identifier or download link of the data explicitly in the metadata (for example with "
        "schema:distribution or dcat:distribution) and include the metadata's own identifier.",
    ),
    "F4": (
        "Registered in searchable resources",
        "Make the metadata harvestable and indexable: register the DOI with DataCite, offer schema.org "
        "JSON-LD on the landing page and make sure search engines may crawl it.",
    ),
    "A1": (
        "Standard open protocols and clear access conditions",
        "Serve data and metadata over HTTP(S), state the access level and conditions in the metadata "
        "(for example dct:accessRights) and make that statement machine-readable.",
    ),
    "A2": (
        "Metadata persistence",
        "Publish a persistence policy so that the metadata stays available even if the data is removed, "
        "for example through a tombstone page.",
    ),
    "I1": (
        "Formal knowledge representation",
        "Offer the metadata as RDF (JSON-LD or Turtle), either embedded in the landing page or via "
        "content negotiation, instead of only as plain HTML.",
    ),
    "I2": (
        "FAIR vocabularies",
        "Use resolvable terms from established vocabularies (schema.org, DCAT, Dublin Core, domain "
        "ontologies) in the metadata.",
    ),
    "I3": (
        "Qualified links to other resources",
        "Link to related resources with typed relations and persistent identifiers: ORCID for people, "
        "ROR for institutions, DOIs for publications and related datasets.",
    ),
    "R1": (
        "Content description",
        "Describe what the data contains: resource type, file types and sizes, and the measured variables "
        "or observation types.",
    ),
    "R1.1": (
        "Clear data licence",
        "State a standard, machine-readable licence (for example a Creative Commons licence URL) in the "
        "metadata, using dct:license or schema:license.",
    ),
    "R1.2": (
        "Provenance",
        "Record who created the data, from which sources or instruments, when, and in which versions, "
        "ideally with PROV-O or linked persistent identifiers.",
    ),
    "R1.3": (
        "Community standards and formats",
        "Use metadata standards and open file formats that are common in your research community, and "
        "check that the repository's re3data entry lists them.",
    ),
}


def _r(principle, label, ok, fail, partial=None):
    return {"principle": principle, "label": label, "ok": ok, "fail": fail, "partial": partial}


RECOMMENDATIONS = {
    # ----------------------------------------------------------- FAIR Champion
    # (Gen3 core tests; "indeterminate" results are stored as 0.5, hence partial)
    "Champion-MetadataIdentifierUniqe": _r(
        "F1", "Unique identifier of the metadata record",
        "The metadata record has a recognised unique identifier.",
        "No recognised unique identifier (for example a DOI or URL) was found for the metadata record. "
        "Assign a globally unique identifier.",
        "The test could not be decided (indeterminate). Check that the metadata record has a "
        "recognised unique identifier such as a DOI.",
    ),
    "Champion-MetadataIdentifierPersistent": _r(
        "F1", "Persistence of the metadata identifier",
        "The metadata identifier follows a persistent identifier scheme.",
        "The metadata identifier does not look persistent. Use a persistent scheme such as DOI or "
        "Handle instead of a plain URL.",
        "The test could not be decided (indeterminate). Check that the metadata identifier uses a "
        "persistent scheme such as DOI or Handle.",
    ),
    "Champion-MetadataIdentifierFound": _r(
        "F3", "Metadata identifier stated in the metadata",
        "The metadata contains its own identifier.",
        "The metadata does not contain its own identifier. Add it, for example as schema:identifier "
        "or dct:identifier.",
        "The test could not be decided (indeterminate). Check that the metadata contains its own "
        "identifier.",
    ),
    "Champion-DataIdentifierFound": _r(
        "F3", "Data identifier stated in the metadata",
        "The metadata states the identifier of the data.",
        "The metadata does not point to the data identifier. Add it with a property such as "
        "schema:distribution, schema:mainEntity or foaf:primaryTopic.",
        "The test could not be decided (indeterminate). Check that the metadata points to the "
        "data identifier.",
    ),
    "Champion-DiscoverableInBing": _r(
        "F4", "Findable in a major search engine",
        "The resource was found via a major search engine.",
        "The resource was not found via Bing. Check that the landing page is crawlable (robots.txt, "
        "sitemap) and carries schema.org metadata. Newly published records may need time to be indexed.",
        "The test could not be decided (indeterminate). Check that the landing page is crawlable "
        "and carries schema.org metadata.",
    ),
    "Champion-MetadataOpenProtocol": _r(
        "A1", "Open protocol for metadata retrieval",
        "The metadata identifier resolves through an open, free protocol.",
        "The metadata identifier does not resolve through a recognised open protocol. Use DOI, "
        "Handle or an HTTP(S) URL.",
        "The test could not be decided (indeterminate). Check that the metadata resolves through "
        "an open, free protocol.",
    ),
    "Champion-DataOpenProtocol": _r(
        "A1", "Open protocol for data retrieval",
        "The data identifier resolves through an open, free protocol.",
        "The data identifier does not resolve through a recognised open protocol. Use DOI, Handle "
        "or an HTTP(S) URL.",
        "The test could not be decided (indeterminate). Check that the data resolves through an "
        "open, free protocol.",
    ),
    "Champion-MetadataAuthentication": _r(
        "A1", "Access procedure for metadata",
        "The metadata can be reached through a protocol that supports authentication and "
        "authorisation, or its access rights are documented.",
        "No access procedure for the metadata was found. Add dct:accessRights to the metadata and "
        "describe how restricted resources can be requested.",
        "The test could not be decided (indeterminate). Check that the access rights for the "
        "metadata are documented.",
    ),
    "Champion-DataAuthentication": _r(
        "A1", "Access procedure for data",
        "The data can be reached through a protocol that supports authentication and authorisation, "
        "or its access rights are documented.",
        "No access procedure for the data was found. Add dct:accessRights to the metadata and "
        "describe how restricted data can be requested.",
        "The test could not be decided (indeterminate). Check that the access rights for the data "
        "are documented.",
    ),
    "Champion-MetadataPersistence": _r(
        "A2", "Metadata persistence policy",
        "The metadata is expected to remain available in the long term.",
        "No persistence policy was found in the metadata. Publish one and reference it, for example "
        "with the persistencePolicy predicate.",
        "The test could not be decided (indeterminate). Check whether a metadata persistence "
        "policy is documented.",
    ),
    "Champion-MachineSyntax": _r(
        "I1", "Formal knowledge representation (weak)",
        "The record is available in a formal, machine-readable knowledge representation language.",
        "No formal knowledge representation language could be detected. Offer the record as "
        "JSON-LD, Turtle or another machine-readable RDF syntax.",
        "The test could not be decided (indeterminate). Check that the record is available in a "
        "formal, machine-readable format.",
    ),
    "Champion-MachineSemantic": _r(
        "I1", "Linked data record (strong)",
        "The record is represented as linked data.",
        "The record is not represented as linked data. This is demanding for many datasets; "
        "consider it mainly for data that is already RDF-like (thesauri, observations with "
        "ontology terms).",
        "The test could not be decided (indeterminate). Check that the record is represented as "
        "linked data.",
    ),
    "Champion-ResolvabilityOfTerms": _r(
        "I2", "Metadata terms resolve",
        "The terms used in the metadata resolve to definitions in published vocabularies.",
        "The metadata uses terms that do not resolve. Replace them with terms from published "
        "vocabularies such as schema.org, DCAT or AGROVOC.",
        "The test could not be decided (indeterminate). Check that the metadata terms resolve to "
        "definitions.",
    ),
    "Champion-ResolvabilityOfValues": _r(
        "I2", "Metadata values resolve",
        "The values used in the metadata resolve to linked data or definitions.",
        "The metadata values do not resolve to linked data. Use vocabularies that are published as "
        "linked data (schema.org, DCAT, Dublin Core, AGROVOC).",
        "The test could not be decided (indeterminate). Check that the metadata values resolve.",
    ),
    "Champion-QualifiedRefs": _r(
        "I3", "Outward references to third-party resources",
        "The metadata links outward to third-party resources.",
        "No outward links to third-party resources were found. Add related identifiers (ORCID, ROR, "
        "DOIs of related work).",
        "The test could not be decided (indeterminate). Check that the metadata links outward to "
        "third-party resources.",
    ),
    "Champion-LocalXRefs": _r(
        "I3", "Qualified links to related research objects",
        "The metadata contains qualified (typed) links to related research objects.",
        "No qualified links to related research objects were found. Link persons with ORCID, "
        "institutions with ROR and publications with DOIs.",
        "The test could not be decided (indeterminate). Check for qualified links (ORCID, ROR, "
        "DOI) to related research objects.",
    ),
    "Champion-LicenseStrong": _r(
        "R1.1", "Licence in linked-data metadata (strong)",
        "The metadata points to a valid, standard licence.",
        "The metadata has no valid licence pointer. Add a licence URL with dct:license or "
        "schema:license.",
        "The test could not be decided (indeterminate). Check that the metadata points to a valid "
        "licence.",
    ),
    "Champion-LicenseWeak": _r(
        "R1.1", "Licence mentioned in metadata (weak)",
        "The metadata mentions a licence.",
        "No licence was found anywhere in the metadata. State a licence, preferably a Creative "
        "Commons or Open Data Commons licence.",
        "The test could not be decided (indeterminate). Check that a licence is mentioned in the "
        "metadata.",
    ),

    # --------------------------------------------------------------- F-UJI
    # (the tool gives all sub-tests of one metric the same score, so texts are per metric)
    "FsF-GloballyUniqueIdentifierMetric": _r(
        "F1", "Globally unique data identifier",
        "The data has a globally unique identifier.",
        "No resolvable, well-formed identifier was found for the data. Assign a DOI or another "
        "resolvable identifier.",
        "The identifier was only partly recognised as globally unique. Check that it resolves and follows "
        "a standard syntax.",
    ),
    "FsF-PersistentIdentifierMetric": _r(
        "F1", "Persistent data identifier",
        "The data has a persistent, resolvable identifier.",
        "The identifier is not a persistent identifier. Use DOI, Handle or ARK instead of a plain URL.",
        "The identifier follows a persistent scheme, but it does not resolve properly. Check that the DOI "
        "points to a working landing page.",
    ),
    "FsF-DescriptiveCoreMetadataMetric": _r(
        "F2", "Core descriptive metadata",
        "Core descriptive and citation metadata is available.",
        "Core metadata (creator, title, identifier, publisher, date, summary, keywords) could not be "
        "found. Add it to the landing page and the DataCite record.",
        "Some core metadata elements are missing. Check creator, publication date, summary and keywords.",
    ),
    "FsF-InclusionOfDataIdentifierInMetadataMetric": _r(
        "F3", "Data identifier and content info in metadata",
        "The metadata contains data content information and a link to the data.",
        "The metadata does not contain a PID or URL that points to the downloadable data (and no data "
        "content information such as file name, size and type). Add a download URL or PID.",
        "Only part of this information is present, for example the data link or the file information "
        "is missing.",
    ),
    "FsF-SearchableMetadataMetric": _r(
        "F4", "Metadata indexable by search engines and registries",
        "The metadata can be ingested by search engines and is registered in a research registry.",
        "The metadata is not offered in a format that major search engines can ingest (JSON-LD, "
        "Dublin Core, RDFa), or it is not registered in a research registry such as DataCite. Add "
        "JSON-LD to the landing page and register the DOI with DataCite.",
        "Only part of this is in place (search-engine formats or registry registration). Add the "
        "missing one if the tool tests both.",
    ),
    "FsF-AccessConditionsMetric": _r(
        "A1", "Access level and conditions in metadata",
        "The metadata states access level and conditions, in machine-readable form.",
        "The metadata does not state access rights. Add the access level (public, embargoed, "
        "restricted) and conditions, for example with dct:accessRights.",
        "Access information exists but is incomplete or not machine-readable. Use a controlled "
        "vocabulary such as the COAR access rights terms.",
    ),
    "FsF-StandardCommunicationProtocolMetadataMetric": _r(
        "A1", "Landing page via standard protocol",
        "The landing page is reachable via a standard web protocol.",
        "The landing page is not reachable via a standard protocol. Serve it via HTTPS.",
    ),
    "FsF-StandardCommunicationProtocolDataMetric": _r(
        "A1", "Data link via standard protocol",
        "The metadata includes a resolvable data link based on a standard web protocol.",
        "The metadata does not include a resolvable link to the data. Add a download URL served via HTTPS.",
    ),
    "FsF-FormalMetadataRepresentationMetric": _r(
        "I1", "Metadata in a formal representation",
        "The metadata is available in a formal, machine-parsable representation.",
        "No parsable structured metadata was found. Embed JSON-LD in the landing page and offer RDF "
        "through content negotiation.",
        "Only one of the two routes works (embedded metadata or content negotiation). Add the other.",
    ),
    "FsF-SemanticMetadataResourcesMetric": _r(
        "I2", "Semantic resources in metadata",
        "The metadata uses namespaces of known semantic resources.",
        "No namespaces of known semantic resources were identified in the metadata. Use terms from "
        "known vocabularies and ontologies (schema.org, DCAT, AGROVOC and similar).",
        "Vocabulary namespaces are present, but not all of them belong to known semantic resources.",
    ),
    "FsF-LinksToRelatedEntitiesMetric": _r(
        "I3", "Links to related entities",
        "Related resources are linked with machine-readable identifiers.",
        "The metadata does not mention related resources. Add related identifiers such as publications, "
        "earlier versions, funders and contributors' ORCIDs.",
        "Related resources are mentioned but without machine-readable links. Use DOIs or other persistent "
        "identifiers.",
    ),
    "FsF-ContentDescriptionMetric": _r(
        "R1", "Data content description",
        "The metadata describes the data content and it matches the data.",
        "The metadata says little about the data content. Add resource type, file size and type, and the "
        "measured variables.",
        "The data content is only partly described, or it does not fully match the data. Check resource "
        "type, file information and measured variables.",
    ),
    "FsF-LicenseInformationMetric": _r(
        "R1.1", "Licence information",
        "A valid, recognised licence is given.",
        "No licence information was found. State a standard licence in the metadata.",
        "A licence is given but is not recognised. Use a licence from the SPDX list, for example a "
        "Creative Commons licence URL.",
    ),
    "FsF-ProvenanceInformationMetric": _r(
        "R1.2", "Provenance information",
        "The metadata contains provenance information in a formal form.",
        "No provenance information was found. Add sources, creation date, contributors and version "
        "information.",
        "Provenance elements are present but not expressed with a formal ontology such as PROV-O.",
    ),
    "FsF-CommunityMetadataStandardMetric": _r(
        "R1.3", "Community metadata standard",
        "A community metadata standard was detected and is listed for the repository.",
        "No community metadata standard was detected. Check which standard your community uses (for "
        "example ISO 19115 for geodata) and provide metadata in it.",
        "A standard was detected, but it is not listed in the repository's re3data record, or only a "
        "multidisciplinary standard was found.",
    ),
    "FsF-DataFileFormatMetric": _r(
        "R1.3", "Data file format",
        "The data file format is open, long-term or scientific.",
        "The data file format is not on the lists of recommended formats. Provide the data in an open "
        "format such as CSV, GeoTIFF or NetCDF, and state the format in the metadata.",
        "Only some of the data files use recommended formats.",
    ),

    # F-UJI v0.8 only: identifier checks split into metadata / data variants
    "FsF-UniqueMetadataIdentifierMetric": _r(
        "F1", "Unique metadata identifier",
        "The metadata identifier follows a recognised unique identifier syntax.",
        "The metadata identifier does not follow a recognised unique identifier syntax (IRI, URL, UUID, "
        "hash or PID). Assign a URL, UUID or a persistent identifier such as a DOI.",
        "The metadata identifier is only partly recognised as unique.",
    ),
    "FsF-UniqueDataIdentifierMetric": _r(
        "F1", "Unique data identifier",
        "The data identifier follows a recognised unique identifier syntax.",
        "The data identifier does not follow a recognised unique identifier syntax (IRI, URL, UUID, hash "
        "or PID). Give the data a resolvable identifier.",
        "The data identifier is only partly recognised as unique.",
    ),
    "FsF-MetadataPIDSyntaxMetric": _r(
        "F1", "Metadata identifier is a persistent identifier",
        "The metadata identifier follows a persistent identifier syntax.",
        "The metadata identifier does not follow a persistent identifier syntax. Use a DOI, Handle or ARK "
        "instead of a plain URL.",
        "The metadata identifier is only partly recognised as a persistent identifier.",
    ),
    "FsF-MetadataPIDRegisteredMetric": _r(
        "F1", "Metadata PID is registered",
        "The persistent identifier of the metadata is registered with a PID authority.",
        "The metadata identifier is not registered and maintained by a PID authority. Register it, for "
        "example as a DOI with DataCite.",
        "The registration of the metadata identifier could only be partly confirmed.",
    ),
    "FsF-DataPIDSyntaxMetric": _r(
        "F1", "Data identifier is a persistent identifier",
        "The data identifier follows a persistent identifier syntax.",
        "The data identifier does not follow a persistent identifier syntax. Give the data its own DOI, "
        "Handle or ARK.",
        "The data identifier is only partly recognised as a persistent identifier.",
    ),
    "FsF-DataPIDRegisteredMetric": _r(
        "F1", "Data PID is registered",
        "The persistent identifier of the data is registered with a PID authority.",
        "The data identifier is not registered and maintained by a PID authority. Register it, for "
        "example as a DOI with DataCite.",
        "The registration of the data identifier could only be partly confirmed.",
    ),
    "FsF-MetadataRetrievableMetric": _r(
        "A1", "Metadata retrievable via its identifier",
        "The metadata can be retrieved through its identifier.",
        "The metadata could not be retrieved through its identifier. Check that the DOI or URL resolves "
        "to a working landing page.",
        "The metadata could only be retrieved in part.",
    ),
    "FsF-DataRetrievableMetric": _r(
        "A1", "Data retrievable via identifiers in the metadata",
        "The data can be retrieved through the identifiers given in the metadata.",
        "The data could not be retrieved through the identifiers given in the metadata. Check that the "
        "download links work.",
        "Only some of the data identifiers in the metadata lead to retrievable data.",
    ),
    "FsF-MetadataStandardProtocolMetric": _r(
        "A1", "Metadata identifier uses a standard protocol",
        "The identifier leading to the metadata indicates a standardised web protocol.",
        "The identifier leading to the metadata does not indicate a standard web protocol. Use an "
        "HTTPS-based identifier such as a DOI.",
    ),
    "FsF-DataStandardProtocolMetric": _r(
        "A1", "Data identifier uses a standard protocol",
        "The identifier leading to the data indicates a standardised web protocol.",
        "The identifier leading to the data does not indicate a standard web protocol. Serve the data via "
        "HTTPS.",
    ),
    "FsF-MetadataAuthProtocolMetric": _r(
        "A1", "Metadata protocol supports authentication",
        "The protocol used to reach the metadata supports authentication.",
        "The protocol of the metadata identifier does not support authentication. Use HTTPS-based "
        "identifiers.",
    ),
    "FsF-DataAuthProtocolMetric": _r(
        "A1", "Data protocol supports authentication",
        "The protocol used to reach the data supports authentication.",
        "The protocol of the data links does not support authentication. Serve the data via HTTPS.",
    ),

    # ------------------------------------------------------- FAIR-Checker
    "FC-UniqueIDs-F1A": _r(
        "F1", "Unique identifier reachable",
        "The resource identifier is a reachable URL.",
        "The resource identifier is not a reachable URL. Make sure it resolves, ideally via a persistent "
        "URL such as a DOI.",
        "The identifier is reachable but not recognised as persistent. Prefer a DOI or PURL.",
    ),
    "FC-PersistentIDs-F1B": _r(
        "F1", "Persistent identifiers in metadata",
        "The metadata uses identifiers.org namespaces and an identifier property.",
        "No persistent identifier namespaces or identifier property were found in the metadata. Add "
        "schema:identifier or dct:identifier with a DOI.",
        "Only one of the two checks passed (identifiers.org namespace or identifier property).",
    ),
    "FC-StructuredMetadata-F2A": _r(
        "F2", "Structured metadata",
        "Structured metadata with key descriptive properties was found.",
        "No RDF metadata was found. Embed JSON-LD with title, description and access or download URLs.",
        "RDF metadata exists, but key properties (title, description, access URL) are missing.",
    ),
    "FC-SharedVocabulariesForMetadata-F2B": _r(
        "F2", "Shared vocabularies for metadata",
        "All used vocabulary terms are known in major registries.",
        "None of the used vocabulary terms is known in the major ontology registries (OLS, BioPortal, "
        "LOV). Use well-established vocabularies.",
        "Some, but not all, used vocabulary terms are known in the major registries.",
    ),
    "FC-OpenResolutionProtocol-A1.1": _r(
        "A1", "Open resolution protocol",
        "The resource is accessible via an open protocol (HTTP).",
        "The resource is not accessible via an open protocol. Serve it via HTTP(S).",
    ),
    "FC-AuthorisationProcedureOrAccessRights-A1.2": _r(
        "A1", "Access rights in metadata",
        "Access rights or a licence are specified in the metadata.",
        "No access rights were found in the metadata. Add dct:accessRights, dct:rights or dct:license.",
    ),
    "FC-MachineReadableFormat-I1": _r(
        "I1", "Machine-readable format",
        "RDF triples were found in the metadata.",
        "No RDF triples were found in the metadata. Embed JSON-LD or RDFa in the landing page.",
        "Only a small amount of RDF was found in the metadata.",
    ),
    "FC-UseSharedOntologies-I2": _r(
        "I2", "Shared ontologies",
        "All used ontology terms are known in major registries.",
        "None of the used ontology terms is known in major registries (OLS, BioPortal, LOV). Use "
        "established ontologies.",
        "Some, but not all, ontology terms are known in major registries.",
    ),
    "FC-ExternalLinks-I3": _r(
        "I3", "External links",
        "The metadata uses URIs from at least three different authorities.",
        "The metadata links to too few external authorities. Link to ORCID, ROR, related DOIs and "
        "vocabularies.",
        "The metadata links to some external authorities, but fewer than three.",
    ),
    "FC-MetadataIncludesLicense-R1.1": _r(
        "R1.1", "Licence in metadata",
        "A licence property was found in the metadata.",
        "No licence property was found. Add dct:license or schema:license with a licence URL.",
    ),
    "FC-MetadataIncludesProvenance-R1.2": _r(
        "R1.2", "Provenance in metadata",
        "A provenance property was found in the metadata.",
        "No provenance property was found. Add PROV, Dublin Core or PAV properties such as creator, "
        "created, source or version.",
    ),
    "FC-CommunityStandards-R1.3": _r(
        "R1.3", "Community standards",
        "All used ontology terms are known in major registries.",
        "No ontology terms known in major registries were found. Use community vocabularies.",
        "Some, but not all, ontology terms are known in major registries.",
    ),
}