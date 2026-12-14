# metric_mappings.py

from rdflib import Namespace

FAIRAGRO = Namespace("https://fairagro.net/ontology#")

champion_metric_mapping = {
    "LicenseStrong": FAIRAGRO["Champion-LicenseStrong"],
    "LicenseWeak": FAIRAGRO["Champion-LicenseWeak"],
    "QualifiedRefs": FAIRAGRO["Champion-QualifiedRefs"],
    "LocalXRefs": FAIRAGRO["Champion-LocalXRefs"],
    "MachineSyntax": FAIRAGRO["Champion-MachineSyntax"],
    "MachineSemantic": FAIRAGRO["Champion-MachineSemantic"],
    "DiscoverableInBing": FAIRAGRO["Champion-DiscoverableInBing"],
    "MetadataIdentifierFound": FAIRAGRO["Champion-MetadataIdentifierFound"],
    "DataIdentifierFound": FAIRAGRO["Champion-DataIdentifierFound"],
    "MetadataIdentifierUniqe": FAIRAGRO["Champion-MetadataIdentifierUniqe"],
    "MetadataIdentifierPersistent": FAIRAGRO["Champion-MetadataIdentifierPersistent"],
    "MetadataPersistence": FAIRAGRO["Champion-MetadataPersistence"],
    "DataAuthentication": FAIRAGRO["Champion-DataAuthentication"],
    "MetadataAuthentication": FAIRAGRO["Champion-MetadataAuthentication"],
    "DataOpenProtocol": FAIRAGRO["Champion-DataOpenProtocol"],
    "MetadataOpenProtocol": FAIRAGRO["Champion-MetadataOpenProtocol"],
    "ResolvabilityOfTerms": FAIRAGRO["Champion-ResolvabilityOfTerms"],
    "ResolvabilityOfValues": FAIRAGRO["Champion-ResolvabilityOfValues"],
}

fuji_metric_mapping_v05 = {
    "FsF-F1-01D-1": FAIRAGRO["FsF-GloballyUniqueIdentifierMetric-1"],
    "FsF-F1-01D-2": FAIRAGRO["FsF-GloballyUniqueIdentifierMetric-2"],
    "FsF-F1-02D-1": FAIRAGRO["FsF-PersistentIdentifierMetric-1"],
    "FsF-F1-02D-2": FAIRAGRO["FsF-PersistentIdentifierMetric-2"],
    "FsF-F2-01M-1": FAIRAGRO["FsF-DescriptiveCoreMetadataMetric-1"],
    "FsF-F2-01M-2": FAIRAGRO["FsF-DescriptiveCoreMetadataMetric-2"],
    "FsF-F2-01M-3": FAIRAGRO["FsF-DescriptiveCoreMetadataMetric-3"],
    "FsF-F3-01M-1": FAIRAGRO["FsF-InclusionOfDataIdentifierInMetadataMetric-1"],
    "FsF-F3-01M-2": FAIRAGRO["FsF-InclusionOfDataIdentifierInMetadataMetric-2"],
    "FsF-F4-01M-1": FAIRAGRO["FsF-SearchableMetadataMetric-1"],
    "FsF-F4-01M-2": FAIRAGRO["FsF-SearchableMetadataMetric-2"],
    "FsF-A1-01M-1": FAIRAGRO["FsF-AccessConditionsMetric-1"],
    "FsF-A1-01M-2": FAIRAGRO["FsF-AccessConditionsMetric-2"],
    "FsF-A1-01M-3": FAIRAGRO["FsF-AccessConditionsMetric-3"],
    "FsF-A1-02M-1": FAIRAGRO["FsF-StandardCommunicationProtocolMetadataMetric-1"],
    "FsF-A1-03D-1": FAIRAGRO["FsF-StandardCommunicationProtocolDataMetric-1"],
    "FsF-I1-01M-1": FAIRAGRO["FsF-FormalMetadataRepresentationMetric-1"],
    "FsF-I1-01M-2": FAIRAGRO["FsF-FormalMetadataRepresentationMetric-2"],
    "FsF-I2-01M-1": FAIRAGRO["FsF-SemanticMetadataResourcesMetric-1"],
    "FsF-I2-01M-2": FAIRAGRO["FsF-SemanticMetadataResourcesMetric-2"],
    "FsF-I3-01M-1": FAIRAGRO["FsF-LinksToRelatedEntitiesMetric-1"],
    "FsF-I3-01M-2": FAIRAGRO["FsF-LinksToRelatedEntitiesMetric-2"],
    "FsF-R1-01MD-1": FAIRAGRO["FsF-ContentDescriptionMetric-1"],
    "FsF-R1-01MD-1a": FAIRAGRO["FsF-ContentDescriptionMetric-1a"],
    "FsF-R1-01MD-1b": FAIRAGRO["FsF-ContentDescriptionMetric-1b"],
    "FsF-R1-01MD-2": FAIRAGRO["FsF-ContentDescriptionMetric-2"],
    "FsF-R1-01MD-2a": FAIRAGRO["FsF-ContentDescriptionMetric-2a"],
    "FsF-R1-01MD-2b": FAIRAGRO["FsF-ContentDescriptionMetric-2b"],
    "FsF-R1-01MD-3": FAIRAGRO["FsF-ContentDescriptionMetric-3"],
    "FsF-R1-01MD-4": FAIRAGRO["FsF-ContentDescriptionMetric-4"],
    "FsF-R1.1-01M-1": FAIRAGRO["FsF-LicenseInformationMetric-1"],
    "FsF-R1.1-01M-2": FAIRAGRO["FsF-LicenseInformationMetric-2"],
    "FsF-R1.2-01M-1": FAIRAGRO["FsF-ProvenanceInformationMetric-1"],
    "FsF-R1.2-01M-2": FAIRAGRO["FsF-ProvenanceInformationMetric-2"],
    "FsF-R1.3-01M-1": FAIRAGRO["FsF-CommunityMetadataStandardMetric-1"],
    "FsF-R1.3-01M-2": FAIRAGRO["FsF-CommunityMetadataStandardMetric-2"],
    "FsF-R1.3-01M-3": FAIRAGRO["FsF-CommunityMetadataStandardMetric-3"],
    "FsF-R1.3-02D-1": FAIRAGRO["FsF-DataFileFormatMetric-1"],
    "FsF-R1.3-02D-1a": FAIRAGRO["FsF-DataFileFormatMetric-1a"],
    "FsF-R1.3-02D-1b": FAIRAGRO["FsF-DataFileFormatMetric-1b"],
    "FsF-R1.3-02D-1c": FAIRAGRO["FsF-DataFileFormatMetric-1c"]
}

fuji_metric_mapping_v08 = {
    # F1
    "FsF-F1-01MD-1": FAIRAGRO["FsF-UniqueMetadataIdentifierMetric-1"],
    "FsF-F1-01MD-2": FAIRAGRO["FsF-UniqueDataIdentifierMetric-2"],
    "FsF-F1-02MD-1": FAIRAGRO["FsF-MetadataPIDSyntaxMetric-1"],
    "FsF-F1-02MD-2": FAIRAGRO["FsF-MetadataPIDRegisteredMetric-2"],
    "FsF-F1-02MD-4": FAIRAGRO["FsF-DataPIDSyntaxMetric-4"],
    "FsF-F1-02MD-5": FAIRAGRO["FsF-DataPIDRegisteredMetric-5"],
    # F2
    "FsF-F2-01M-2": FAIRAGRO["FsF-DescriptiveCoreMetadataMetric-2"],
    "FsF-F2-01M-3": FAIRAGRO["FsF-DescriptiveCoreMetadataMetric-3"],
    # F3
    "FsF-F3-01M-2": FAIRAGRO["FsF-InclusionOfDataIdentifierInMetadataMetric-2"],
    # F4
    "FsF-F4-01M-1": FAIRAGRO["FsF-SearchableMetadataMetric-1"],
    # A1
    "FsF-A1-01M-1": FAIRAGRO["FsF-AccessConditionsMetric-1"],
    "FsF-A1-02MD-1": FAIRAGRO["FsF-MetadataRetrievableMetric-1"],
    "FsF-A1-02MD-2": FAIRAGRO["FsF-DataRetrievableMetric-2"],
    # A1.1
    "FsF-A1.1-01MD-1": FAIRAGRO["FsF-MetadataStandardProtocolMetric-1"],
    "FsF-A1.1-01MD-2": FAIRAGRO["FsF-DataStandardProtocolMetric-2"],
    # A1.2
    "FsF-A1.2-01MD-1": FAIRAGRO["FsF-MetadataAuthProtocolMetric-1"],
    "FsF-A1.2-01MD-2": FAIRAGRO["FsF-DataAuthProtocolMetric-2"],
    # I1
    "FsF-I1-01M-1": FAIRAGRO["FsF-FormalMetadataRepresentationMetric-1"],
    "FsF-I1-01M-2": FAIRAGRO["FsF-FormalMetadataRepresentationMetric-2"],
    # I2
    "FsF-I2-01M-2": FAIRAGRO["FsF-SemanticMetadataResourcesMetric-2"],
    # I3
    "FsF-I3-01M-1": FAIRAGRO["FsF-LinksToRelatedEntitiesMetric-1"],
    "FsF-I3-01M-2": FAIRAGRO["FsF-LinksToRelatedEntitiesMetric-2"],
    # R1
    "FsF-R1-01M-1": FAIRAGRO["FsF-ContentDescriptionMetric-1"],
    "FsF-R1-01M-2": FAIRAGRO["FsF-ContentDescriptionMetric-2"],
    # R1.1
    "FsF-R1.1-01M-1": FAIRAGRO["FsF-LicenseInformationMetric-1"],
    # R1.2
    "FsF-R1.2-01M-1": FAIRAGRO["FsF-ProvenanceInformationMetric-1"],
    "FsF-R1.2-01M-2": FAIRAGRO["FsF-ProvenanceInformationMetric-2"],
    # R1.3
    "FsF-R1.3-01M-1": FAIRAGRO["FsF-CommunityMetadataStandardMetric-1"],
    "FsF-R1.3-01M-3": FAIRAGRO["FsF-CommunityMetadataStandardMetric-3"],
    "FsF-R1.3-02D-1": FAIRAGRO["FsF-DataFileFormatMetric-1"],
}

fc_metric_mapping = {
    "F1A": FAIRAGRO["FC-UniqueIDs-F1A"],
    "F1B": FAIRAGRO["FC-PersistentIDs-F1B"],
    "F2A": FAIRAGRO["FC-StructuredMetadata-F2A"],
    "F2B": FAIRAGRO["FC-SharedVocabulariesForMetadata-F2B"],
    "A11": FAIRAGRO["FC-OpenResolutionProtocol-A1.1"],
    "A12": FAIRAGRO["FC-AuthorisationProcedureOrAccessRights-A1.2"],
    "I1":  FAIRAGRO["FC-MachineReadableFormat-I1"],
    "I2":  FAIRAGRO["FC-UseSharedOntologies-I2"],
    "I3":  FAIRAGRO["FC-ExternalLinks-I3"],
    "R11": FAIRAGRO["FC-MetadataIncludesLicense-R1.1"],
    "R12": FAIRAGRO["FC-MetadataIncludesProvenance-R1.2"],
    "R13": FAIRAGRO["FC-CommunityStandards-R1.3"],
}
