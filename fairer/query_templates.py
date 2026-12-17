# Template queries

from fairer.names import F_UJI, FAIR_CHAMPION, FAIR_CHECKER

# Example DOI used in the single-DOI templates. The dataset IRI is the DOI
# itself, so the query uses the plain (unencoded) DOI URL.
DEFAULT_DOI = "10.20387/bonares-b4h2-yd8t"

# Named graph in the OxyGraph store that holds the FAIR metric definitions.
# Join it inline with GRAPH (all logical datasets live in one store now).
FAIR_METRICS_GRAPH = "https://fairagro.net/triplestore#FAIR_Metrics"

# The data model (per ontology-redesign-plan.md): the dataset IRI is the DOI
# (dqv:computedOn on every measurement), each evaluation run is a
# dqv:QualityMetadata container linked by dqv:hasQualityMetadata, and the
# service of a measurement is its prov:wasAttributedTo.

FAIR_QUERIES = {
    "Sample Triples": """PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
 PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
 PREFIX fairagro: <https://fairagro.net/ontology#>

     SELECT * WHERE {
       ?sub ?pred ?obj .
     } LIMIT 10
     """,

    "Dimensions and their Definitions": """PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX fairagro: <https://fairagro.net/ontology#>

     SELECT ?dimension ?definition WHERE {
       ?dimension a dqv:Dimension .
       OPTIONAL { ?dimension skos:definition ?definition }
     } ORDER BY ?dimension
     """,

    "Quality Services": """PREFIX prov: <http://www.w3.org/ns/prov#>
 PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

     SELECT ?service ?name ?comment ?seeAlso WHERE {
       ?service a prov:SoftwareAgent ;
                rdfs:label ?name .
       OPTIONAL { ?service rdfs:comment ?comment }
       OPTIONAL { ?service rdfs:seeAlso ?seeAlso }
     } ORDER BY ?name ?seeAlso
     """,
}

# Metric filter for the SPARQL Explorer (FAIR metric catalog): (display
# name, IRI) pairs. Dimensions filter via dqv:inDimension, services via
# the metric IRI's prefix.
FAIR_DIMENSIONS = [
    ("Findability", "https://fairagro.net/ontology#findability"),
    ("Accessibility", "https://fairagro.net/ontology#accessibility"),
    ("Interoperability", "https://fairagro.net/ontology#interoperability"),
    ("Reusability", "https://fairagro.net/ontology#reusability"),
]

FAIR_SERVICES = [
    (F_UJI, "https://fairagro.net/ontology#FsF-"),
    (FAIR_CHAMPION, "https://fairagro.net/ontology#Champion-"),
    (FAIR_CHECKER, "https://fairagro.net/ontology#FC-"),
]


def build_metrics_query(dimension: str | None = None,
                        service: str | None = None) -> str:
    """All metrics, optionally filtered by dimension and/or service.

    Both arguments are display names from FAIR_DIMENSIONS / FAIR_SERVICES
    (or None for "All"). Every combination is a valid query, e.g.
    Findability metrics of F-UJI.
    """
    dim_iri = None
    if dimension is not None:
        dim_iri = dict(FAIR_DIMENSIONS)[dimension]
    svc_prefix = None
    if service is not None:
        svc_prefix = dict(FAIR_SERVICES)[service]

    if dim_iri is not None:
        metric_pattern = (
            "  ?metric a dqv:Metric ;\n"
            f"          dqv:inDimension <{dim_iri}> ."
        )
    else:
        metric_pattern = "  ?metric a dqv:Metric ."
    if svc_prefix is not None:
        metric_pattern += (
            f"\n  FILTER (STRSTARTS(STR(?metric), \"{svc_prefix}\"))"
        )

    return f"""PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX fairagro: <https://fairagro.net/ontology#>
 PREFIX owl: <http://www.w3.org/2002/07/owl#>

 SELECT ?metric ?label ?dimension ?definition ?status WHERE {{
 {metric_pattern}
   OPTIONAL {{ ?metric skos:prefLabel ?label }}
   OPTIONAL {{ ?metric dqv:inDimension ?dimension }}
   OPTIONAL {{ ?metric skos:definition ?definition }}
   # Old F-UJI v0.5 sub-tests stay in the catalog for older results.
   OPTIONAL {{ ?metric owl:deprecated ?deprecated }}
   BIND(IF(BOUND(?deprecated), "legacy (F-UJI v0.5)", "current") AS ?status)
 }} ORDER BY ?status ?dimension ?metric
 """


def metrics_filter_description(dimension: str | None,
                               service: str | None) -> str:
    """Caption for the metric filter, describing the active combination."""
    if dimension is None and service is None:
        scope = "All metrics"
    elif dimension is not None and service is not None:
        scope = f"{dimension} metrics from {service}"
    elif dimension is not None:
        scope = f"All {dimension} metrics"
    else:
        scope = f"All {service} metrics"
    return f"{scope}, with their names, dimensions and definitions."


RDI_QUERIES = {
    "Sample Triples": """PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
 PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
 PREFIX fairagro: <https://fairagro.net/ontology#>

 SELECT ?subject ?predicate ?object WHERE {
   ?subject ?predicate ?object .
 } LIMIT 10
 """,

    "All Measurements per Publication": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX prov: <http://www.w3.org/ns/prov#>

 SELECT ?dataset ?title ?metric ?metric_name ?value ?service WHERE {
   ?dataset a dcat:Dataset .
   # Datasets whose title could not be resolved carry no dcterms:title;
   # fall back to the dataset IRI so they still show up.
   OPTIONAL { ?dataset dcterms:title ?t }
   BIND(COALESCE(?t, STR(?dataset)) AS ?title)

   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:isMeasurementOf ?metric ;
                dqv:value ?value ;
                prov:wasAttributedTo ?service .

   OPTIONAL {
     GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
       ?metric skos:prefLabel ?metric_name .
     }
   }
 } ORDER BY ?dataset ?metric
 """,

    "Search Publications by Title": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>

 SELECT ?dataset ?title ?distribution WHERE {
   ?dataset a dcat:Dataset ;
            dcterms:title ?title ;
            dcat:distribution ?distribution .
   # Replace "potato" with your search term.
   FILTER(CONTAINS(LCASE(?title), LCASE("potato")))
 } ORDER BY ?title
 LIMIT 50
 """,

    "Lowest Scoring Publications": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT ?dataset ?title (AVG(xsd:float(?value)) AS ?average_score) (COUNT(?value) AS ?measurements) WHERE {
   ?dataset a dcat:Dataset .
   # Datasets whose title could not be resolved carry no dcterms:title;
   # fall back to the dataset IRI so they still show up.
   OPTIONAL { ?dataset dcterms:title ?t }
   BIND(COALESCE(?t, STR(?dataset)) AS ?title)
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:value ?value .
 } GROUP BY ?dataset ?title
 ORDER BY ?average_score
 LIMIT 20
 """,

    "Score per Dimension per Dataset": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT ?dataset ?title ?dimension_label (AVG(xsd:float(?value)) AS ?average_score) (COUNT(?value) AS ?measurements) WHERE {
   ?dataset a dcat:Dataset .
   # Datasets whose title could not be resolved carry no dcterms:title;
   # fall back to the dataset IRI so they still show up.
   OPTIONAL { ?dataset dcterms:title ?t }
   BIND(COALESCE(?t, STR(?dataset)) AS ?title)
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:value ?value ;
                dqv:isMeasurementOf ?metric .
   GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
     ?metric dqv:inDimension ?dimension .
     OPTIONAL { ?dimension skos:prefLabel ?dimension_label }
   }
 } GROUP BY ?dataset ?title ?dimension_label
 ORDER BY ?title ?dimension_label
 """,

    "Score Statistics per Metric": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT ?metric ?metric_name
   (MIN(xsd:float(?value)) AS ?min_score)
   (MAX(xsd:float(?value)) AS ?max_score)
   (AVG(xsd:float(?value)) AS ?average_score)
   (COUNT(?value) AS ?measurements)
 WHERE {
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:value ?value ;
                dqv:isMeasurementOf ?metric .
   ?dataset a dcat:Dataset .
   OPTIONAL {
     GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
       ?metric skos:prefLabel ?metric_name .
     }
   }
 } GROUP BY ?metric ?metric_name
 ORDER BY ?average_score
 """,

    "Pass Rate per Metric": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT ?metric ?metric_name
   (COUNT(?value) AS ?measurements)
   (SUM(IF(xsd:float(?value) >= 1.0, 1, 0)) AS ?passed)
 WHERE {
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:value ?value ;
                dqv:isMeasurementOf ?metric .
   ?dataset a dcat:Dataset .
   OPTIONAL {
     GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
       ?metric skos:prefLabel ?metric_name .
     }
   }
 } GROUP BY ?metric ?metric_name
 ORDER BY ?passed
 """,

    "Score per Service per Publication": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
  PREFIX dcterms: <http://purl.org/dc/terms/>
  PREFIX dqv: <http://www.w3.org/ns/dqv#>
  PREFIX prov: <http://www.w3.org/ns/prov#>
  PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

  # One row per publication x service: the average of all measurements
  # that service produced for the publication, and how many it produced.
  SELECT ?title ?doi ?service_name (AVG(xsd:float(?value)) AS ?average_score) (COUNT(?value) AS ?measurements) WHERE {
    ?dataset a dcat:Dataset .
    # Datasets whose title could not be resolved carry no dcterms:title;
    # fall back to the dataset IRI so they still show up.
    OPTIONAL { ?dataset dcterms:title ?t }
    BIND(COALESCE(?t, STR(?dataset)) AS ?title)
    BIND(strafter(STR(?dataset), "https://doi.org/") AS ?doi)
    ?measurement a dqv:QualityMeasurement ;
                 dqv:computedOn ?dataset ;
                 dqv:value ?value ;
                 prov:wasAttributedTo ?service .
    BIND(REPLACE(STR(?service), "https://fairagro.net/ontology#", "") AS ?service_name)
  } GROUP BY ?title ?doi ?service_name
  ORDER BY ?title ?service_name
  """,

    "Service Disagreement per Publication": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
  PREFIX dcterms: <http://purl.org/dc/terms/>
  PREFIX dqv: <http://www.w3.org/ns/dqv#>
  PREFIX prov: <http://www.w3.org/ns/prov#>
  PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
  PREFIX fairagro: <https://fairagro.net/ontology#>

  # Per publication: the average score of each service and the spread
  # between the service averages (max minus min, computed from the
  # pairwise absolute differences). High spread = the services disagree
  # about this publication, which usually points at a service-specific
  # issue.
  SELECT ?title ?doi ?fc ?champion ?fuji ?spread WHERE {
    {
      SELECT ?dataset (AVG(xsd:float(?value)) AS ?fc) WHERE {
        ?measurement a dqv:QualityMeasurement ;
                     dqv:computedOn ?dataset ;
                     dqv:value ?value ;
                     prov:wasAttributedTo <https://fairagro.net/ontology#FAIRChecker> .
      } GROUP BY ?dataset
    }
    {
      SELECT ?dataset (AVG(xsd:float(?value)) AS ?champion) WHERE {
        ?measurement a dqv:QualityMeasurement ;
                     dqv:computedOn ?dataset ;
                     dqv:value ?value ;
                     prov:wasAttributedTo <https://fairagro.net/ontology#FAIRChampion> .
      } GROUP BY ?dataset
    }
    {
      SELECT ?dataset (AVG(xsd:float(?value)) AS ?fuji) WHERE {
        ?measurement a dqv:QualityMeasurement ;
                     dqv:computedOn ?dataset ;
                     dqv:value ?value ;
                     prov:wasAttributedTo <https://fairagro.net/ontology#FUJIAutomatedFAIRDataAssessmentTool> .
      } GROUP BY ?dataset
    }
    ?dataset a dcat:Dataset .
    # Datasets whose title could not be resolved carry no dcterms:title;
    # fall back to the dataset IRI so they still show up.
    OPTIONAL { ?dataset dcterms:title ?t }
    BIND(COALESCE(?t, STR(?dataset)) AS ?title)
    BIND(strafter(STR(?dataset), "https://doi.org/") AS ?doi)
    BIND((ABS(?fc - ?champion) + ABS(?fc - ?fuji) + ABS(?champion - ?fuji)) / 2 AS ?spread)
  } ORDER BY DESC(?spread) ?title
  LIMIT 50
  """,

    "Measurements for Specific DOI": f"""PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX prov: <http://www.w3.org/ns/prov#>

 SELECT ?prefLabel ?altLabel ?value ?definition ?service WHERE {{
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn <https://doi.org/{DEFAULT_DOI}> ;
                dqv:isMeasurementOf ?metric ;
                dqv:value ?value ;
                prov:wasAttributedTo ?service .

   GRAPH <{FAIR_METRICS_GRAPH}> {{
     ?metric a dqv:Metric ;
             skos:altLabel ?altLabel ;
             skos:prefLabel ?prefLabel ;
             skos:definition ?definition .
   }}
 }}
 ORDER BY ?prefLabel
 """,

    "Measurements Below Threshold with Metric Definitions": f"""PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
 PREFIX prov: <http://www.w3.org/ns/prov#>

 SELECT ?prefLabel ?altLabel ?value ?definition ?service WHERE {{
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn <https://doi.org/{DEFAULT_DOI}> ;
                dqv:isMeasurementOf ?metric ;
                dqv:value ?value ;
                prov:wasAttributedTo ?service .

   FILTER(?value < 1.0)

   GRAPH <{FAIR_METRICS_GRAPH}> {{
     ?metric a dqv:Metric ;
             skos:altLabel ?altLabel ;
             skos:prefLabel ?prefLabel ;
             skos:definition ?definition .
   }}
 }}
 ORDER BY ?prefLabel
 """,

    "Average Score - Overall": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT (AVG(xsd:float(?value)) AS ?averageOverall)
 WHERE {
   ?measurement a dqv:QualityMeasurement ;
                dqv:computedOn ?dataset ;
                dqv:value ?value .
   ?dataset a dcat:Dataset .
 }
 """,

    "Average Score - Findability": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT (AVG(xsd:float(?fValue)) AS ?averageFindability)
 WHERE {
   ?m a dqv:QualityMeasurement ;
      dqv:computedOn ?dataset ;
      dqv:value ?fValue ;
      dqv:isMeasurementOf ?metric .
   ?dataset a dcat:Dataset .
    GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
      ?metric dqv:inDimension <https://fairagro.net/ontology#findability> .
    }
 }
 """,

    "Average Score - Accessibility": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT (AVG(xsd:float(?aValue)) AS ?averageAccessibility)
 WHERE {
   ?m a dqv:QualityMeasurement ;
      dqv:computedOn ?dataset ;
      dqv:value ?aValue ;
      dqv:isMeasurementOf ?metric .
   ?dataset a dcat:Dataset .
    GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
      ?metric dqv:inDimension <https://fairagro.net/ontology#accessibility> .
    }
 }
 """,

    "Average Score - Interoperability": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 SELECT (AVG(xsd:float(?iValue)) AS ?averageInteroperability)
 WHERE {
   ?m a dqv:QualityMeasurement ;
      dqv:computedOn ?dataset ;
      dqv:value ?iValue ;
      dqv:isMeasurementOf ?metric .
   ?dataset a dcat:Dataset .
    GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
      ?metric dqv:inDimension <https://fairagro.net/ontology#interoperability> .
    }
 }
 """,

    "Average Score - Reusability": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
  PREFIX dqv: <http://www.w3.org/ns/dqv#>
  PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

  SELECT (AVG(xsd:float(?rValue)) AS ?averageReusability)
  WHERE {
    ?m a dqv:QualityMeasurement ;
       dqv:computedOn ?dataset ;
       dqv:value ?rValue ;
       dqv:isMeasurementOf ?metric .
    ?dataset a dcat:Dataset .
    GRAPH <https://fairagro.net/triplestore#FAIR_Metrics> {
      ?metric dqv:inDimension <https://fairagro.net/ontology#reusability> .
    }
  }
  """,

}

# Health-check templates: spot publications whose evaluation data is
# incomplete or broken. The "normal" measurement count is derived from
# the data (the count shared by most publications), never hard-coded.
# Counts span every run of a publication: the store keeps the per-run
# history, and a normally re-evaluated publication simply accumulates
# the same measurement count per run.
RDI_HEALTH_QUERIES = {
    "Publications with Unusual Measurement Counts": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>

 # Publications whose number of quality measurements differs from the
 # normal count (the count shared by most publications in this dataset).
 SELECT ?dataset ?title ?n WHERE {
   ?dataset a dcat:Dataset .
   # Datasets whose title could not be resolved carry no dcterms:title;
   # fall back to the dataset IRI so they still show up.
   OPTIONAL { ?dataset dcterms:title ?t }
   BIND(COALESCE(?t, STR(?dataset)) AS ?title)
   {
     SELECT ?dataset (COUNT(?measurement) AS ?n) WHERE {
       ?dataset a dcat:Dataset ;
                dqv:hasQualityMetadata ?run .
       ?run dqv:hasQualityMeasurement ?measurement .
       ?measurement a dqv:QualityMeasurement .
     } GROUP BY ?dataset
   }
   {
     SELECT (MIN(?count) AS ?typical) WHERE {
       {
         SELECT ?count (COUNT(?ds) AS ?frequency) WHERE {
           {
             SELECT ?ds (COUNT(?m) AS ?count) WHERE {
               ?ds a dcat:Dataset ;
                   dqv:hasQualityMetadata ?d .
               ?d dqv:hasQualityMeasurement ?m .
               ?m a dqv:QualityMeasurement .
             } GROUP BY ?ds
           }
         } GROUP BY ?count
       }
       {
         SELECT (MAX(?frequency2) AS ?maxfreq) WHERE {
           {
             SELECT ?count2 (COUNT(?ds2) AS ?frequency2) WHERE {
               {
                 SELECT ?ds2 (COUNT(?m2) AS ?count2) WHERE {
                   ?ds2 a dcat:Dataset ;
                       dqv:hasQualityMetadata ?d2 .
                   ?d2 dqv:hasQualityMeasurement ?m2 .
                   ?m2 a dqv:QualityMeasurement .
                 } GROUP BY ?ds2
               }
             } GROUP BY ?count2
           }
         }
       }
       FILTER (?frequency = ?maxfreq)
     }
   }
   FILTER (?n != ?typical)
 } ORDER BY ?n ?title
 """,

    "Publications with All-Zero Scores": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
 PREFIX dcterms: <http://purl.org/dc/terms/>
 PREFIX dqv: <http://www.w3.org/ns/dqv#>
 PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

 # Publications where every single quality measurement is 0.0 -
 # typically broken or unreachable data.
 SELECT ?dataset ?title ?total WHERE {
   ?dataset a dcat:Dataset .
   # Datasets whose title could not be resolved carry no dcterms:title;
   # fall back to the dataset IRI so they still show up.
   OPTIONAL { ?dataset dcterms:title ?t }
   BIND(COALESCE(?t, STR(?dataset)) AS ?title)
   {
     SELECT ?dataset (COUNT(?m) AS ?total) WHERE {
       ?dataset a dcat:Dataset ;
                dqv:hasQualityMetadata ?d .
       ?d dqv:hasQualityMeasurement ?m .
       ?m a dqv:QualityMeasurement .
     } GROUP BY ?dataset
   }
   {
     SELECT ?dataset (COUNT(?m) AS ?zeros) WHERE {
       ?dataset a dcat:Dataset ;
                dqv:hasQualityMetadata ?d .
       ?d dqv:hasQualityMeasurement ?m .
       ?m a dqv:QualityMeasurement ;
          dqv:value ?v .
       FILTER (xsd:float(?v) = 0.0)
     } GROUP BY ?dataset
   }
    FILTER (?total = ?zeros)
  } ORDER BY ?title
  """,

    "Publications with Missing Titles": """PREFIX dcat: <http://www.w3.org/ns/dcat#>
  PREFIX dcterms: <http://purl.org/dc/terms/>
  PREFIX dqv: <http://www.w3.org/ns/dqv#>

  # Publications without a usable title: the DOI was not found in any
  # metadata source (DataCite, Crossref, OpenAlex) and the landing page
  # offered no title either. Current data simply omits dcterms:title;
  # the "N/A" check only matches data written before the migration.
  SELECT ?dataset ?title (COUNT(?m) AS ?measurements) WHERE {
    ?dataset a dcat:Dataset .
    ?m a dqv:QualityMeasurement ;
       dqv:computedOn ?dataset .
    OPTIONAL { ?dataset dcterms:title ?title . }
    FILTER (!BOUND(?title) || ?title = "N/A")
  } GROUP BY ?dataset ?title
  ORDER BY ?dataset
  LIMIT 50
  """,
}

RDI_HEALTH_TEMPLATE_DESCRIPTIONS = {
    "Publications with Unusual Measurement Counts": "Publications whose number of quality measurements differs from the normal count – the count shared by most publications in this dataset (missing or extra metrics, e.g. a failed service run).",
    "Publications with All-Zero Scores": "Publications where every single quality measurement is 0.0 – typically broken or unreachable data.",
    "Publications with Missing Titles": "Publications whose title is missing or still the 'N/A' placeholder – the DOI was found in no metadata source (DataCite, Crossref, OpenAlex) and the landing page had no title. The measurement data is fine; only the display metadata is incomplete.",
}

# Short descriptions shown under the template selectbox in the SPARQL Explorer.
FAIR_TEMPLATE_DESCRIPTIONS = {
    "Sample Triples": "The first 10 raw triples of the metric catalog graph – a starting point for writing your own query.",
    "Dimensions and their Definitions": "The four FAIR dimensions (Findability, Accessibility, Interoperability, Reusability) with their definitions.",
    "Quality Services": "The FAIR evaluation services (FAIR Champion, F-UJI, FAIR-Checker) as defined in the catalog – with their descriptions and related links (service endpoint, reference page).",
}

RDI_TEMPLATE_DESCRIPTIONS = {
    "Sample Triples": "The first 10 raw triples of the selected dataset – a starting point for writing your own query.",
    "All Measurements per Publication": "One row per publication × metric: title, score, metric name and the service that produced the measurement.",
    "Search Publications by Title": "Find publications whose title contains a search term – replace 'potato' in the FILTER with your term.",
    "Lowest Scoring Publications": "The 20 publications with the lowest average score across all metrics.",
    "Score per Dimension per Dataset": "Average score per FAIR dimension (F/A/I/R) for every publication – the comparison table.",
    "Score Statistics per Metric": "Min, max, average and count of each metric across the whole dataset.",
    "Pass Rate per Metric": "How often each metric scores 1.0 (pass) and how often it is measured at all.",
    "Score per Service per Publication": "One row per publication x service: DOI, the average of all measurements that service produced for the publication, and the measurement count.",
    "Service Disagreement per Publication": "The three service averages per publication and their spread (max - min), worst first – high spread means the services disagree about a publication, which usually points at a service-specific issue.",
    "Measurements for Specific DOI": "All measurements of a single DOI with full metric names and definitions – replace the DOI in the query.",
    "Measurements Below Threshold with Metric Definitions": "All measurements of the example DOI that are below 1.0, with the metric definitions.",
    "Average Score - Overall": "A single overall average score of the whole dataset.",
    "Average Score - Findability": "Average of all Findability metric scores in the dataset.",
    "Average Score - Accessibility": "Average of all Accessibility metric scores in the dataset.",
    "Average Score - Interoperability": "Average of all Interoperability metric scores in the dataset.",
    "Average Score - Reusability": "Average of all Reusability metric scores in the dataset.",
}

# Visual grouping for the SPARQL Explorer's template picker: each entry is
# (group name, template names) rendered as one bordered box of chips.
# The first template of the first group is the default selection. The
# "Health check" group replaces the former separate category picker.
FAIR_TEMPLATE_GROUPS = [
    ("Overview", ["Sample Triples", "Dimensions and their Definitions",
                  "Quality Services"]),
]

# The 4 dimension and 3 service metric lists of the FAIR catalog are no
# longer static templates: the explorer renders them as a two-axis filter
# (dimension x service, "All" = no filter), so every combination is
# selectable, e.g. the Findability metrics of F-UJI.
METRICS_FILTER = "Metrics by dimension & service"

RDI_TEMPLATE_GROUPS = [
    (
        "Browse",
        ["Sample Triples", "All Measurements per Publication",
         "Search Publications by Title", "Measurements for Specific DOI",
         "Measurements Below Threshold with Metric Definitions"],
    ),
    (
        "Compare & rank",
        ["Lowest Scoring Publications", "Score per Dimension per Dataset",
         "Score Statistics per Metric", "Pass Rate per Metric"],
    ),
    (
        "Averages",
        ["Average Score - Overall", "Average Score - Findability",
         "Average Score - Accessibility", "Average Score - Interoperability",
         "Average Score - Reusability"],
    ),
    (
        "Services",
        ["Score per Service per Publication", "Service Disagreement per Publication"],
    ),
    (
        "Health check",
        ["Publications with Unusual Measurement Counts",
         "Publications with All-Zero Scores",
         "Publications with Missing Titles"],
    ),
]
