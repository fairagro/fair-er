# FAIR-ER – The FAIR Evaluation Repository

FAIR-ER is a web application and linked-data store for the **FAIR evaluation
of research data**. It assesses publications (datasets and other DOI-registered
objects) by their DOI with three independent
evaluation tools, stores the results as [Data Quality Vocabulary
(DQV)](https://www.w3.org/TR/vocab-dqv/) linked data in an
[Oxigraph](https://github.com/oxigraph/oxigraph) triplestore, and provides
interactive tools to explore both the evaluation results and the FAIR metrics
themselves. Each evaluation run is stored as a separate `dqv:QualityMetadata`
container (referenced from the dataset via `dqv:hasQualityMetadata`) whose
`dqv:QualityMeasurement` nodes are linked to the container rather than directly
to the `dcat:Dataset` — a deliberate, documented deviation from the standard
DQV pattern (see `catalog/FAIR_data_quality_metrics.ttl`).

FAIR-ER is part of the [FAIRagro](https://fairagro.net) project — an NFDI
consortium (DFG grant 501899475) building FAIR research-data management for
the agrosystem-research community.

## What it does

- **RDI Overview** (start page) — FAIR scores of all research data
  infrastructures (RDIs) at a glance.
- **RDI Details** — FAIR scores per RDI with metric-level detail,
  FAIR-principle grouping and cross-service agreement analysis.
- **Browse Publications** — search and filter all assessed publications (by
  title, DOI, RDI, type and score) and open their stored results.
- **Evaluate a Publication** — assess one or more publications by DOI with
  the three services, compare their scores per FAIR dimension (Findability,
  Accessibility, Interoperability, Reusability), and download the results as
  RDF (Turtle, RDF/XML, N-Triples or JSON-LD). For DOIs already in the store
  the latest stored results can be shown instead of evaluating again.
- **SPARQL Explorer** — query and explore the linked data of the FAIR metrics
  and the evaluated repositories (read-only in demo mode).
- **Service Status** — traffic-light status of the three external evaluation
  services, checked on the server at most every 10 minutes and shared by all
  visitors; unavailable services are deselected on the evaluation page.
- **About** — the project, the services and their metric sets.
- **AI Analysis** — ask questions about stored results in natural language;
  the assistant answers by querying the triplestore with SPARQL (hidden in
  demo mode).

## The evaluation services

FAIR-ER aggregates results from three well-established, independent tools.
Each tool tests a set of metrics and scores them from 0 to 1; a FAIR
dimension's score is the average of its metric scores. Because the tools use
different metrics, their results are shown side by side rather than merged
into a single number.

Two rules shape the averages:

- **F-UJI sub-tests** — F-UJI checks several metrics with more than one
  sub-test; the sub-tests are averaged into one result per metric. The
  23 sub-tests that only exist in the older F-UJI v0.5 metric set are marked
  as legacy (`owl:deprecated`) in the metric catalog.
- **FAIR Champion and publication types** — FAIR Champion's tests are designed
  for datasets. When a DOI is registered as a publication type (e.g. journal
  article, book, report), its Champion results are kept but left out of the
  averages. The type comes from the DOI registry (DataCite
  `resourceTypeGeneral`, else Crossref or OpenAlex) and is stored as
  `dcterms:type` on the `dcat:Dataset` node; DOIs without a known type count
  as datasets. Results stored before this rule can be given their type with
  `python -m fairer.backfill_object_types --dry-run` (then without
  `--dry-run`).

| Service       | Provider                                   | Endpoint                                        |
| ------------- | ------------------------------------------ | ----------------------------------------------- |
| **FAIR-Checker** | France Bioinformatics                   | `https://fair-checker.france-bioinformatique.fr` |
| **F-UJI**     | PANGAEA (FAIRsFAIR)                        | runs in the local Docker network                |
| **FAIR Champion** | OStrails (successor of the deprecated FES) | `https://tools.ostrails.eu`                    |

## Linking to the app

Other sites (e.g. a publication search) can send a DOI straight to the
**Evaluate a Publication** page; the DOI is filled into the input field and
the visitor only picks the services and starts the evaluation:

```
<app URL>/fair_evaluation?doi=10.5447/ipk/2020/31
```

Repeat `doi=` for several DOIs (up to 10). Full `https://doi.org/…` URLs and
URL-encoded DOIs are accepted. Add `&show=stored` to show the latest stored
results right away instead of prefilling the form.

The analysis pages keep their selection in the URL as well, so a view can be
shared as a link:

```
<app URL>/rdi_evaluation?rdi=BonaRes&tab=Metrics
<app URL>/browse_publications?rdis=OpenAgrar&q=soil
```

`rdi` takes the short RDI name (BonaRes, OpenAgrar, e!DAL-PGP, Thünen,
PUBLISSO), `tab` one of Overview, Metrics, Principles or Service Agreement.
Browse also keeps the type (`type`) and score range (`score`) filters; repeat
`rdis=` for several RDIs.

## Repository layout

```
fair-er/
├── main.py              # Streamlit entry point (branded shell + navigation)
├── app_pages/           # Streamlit pages (RDI, Browse, Evaluate, SPARQL, …)
├── fairer/              # application logic (evaluation, DQV building, scores)
├── catalog/             # FAIRagro metric + service vocabulary (Turtle)
├── example_results/     # stored example DQV graphs used by the demo mode
├── data/                # RDI source data (DOI lists, scraped metadata);
│                        #   data/dois/<rdi>.json: one DOI list per RDI,
│                        #   written by the scrapers in scripts/
├── scripts/             # data-provenance and catalog-builder scripts (DOI
│                        #   lists are harvested via the RDIs' public APIs /
│                        #   OAI-PMH)
├── .streamlit/          # theme configuration
└── static/              # logo + bundled fonts
```

## Running the app

### Docker Compose (demo)

The demo deployment runs the Streamlit app, an Oxigraph store and a local F-UJI
instance together. The F-UJI image is a small local wrapper and has to be built
once before the first start:

```sh
docker build -f fuji-local.Dockerfile -t fuji-local:3.5.0 .
cp .env.demo.example .env.demo   # adjust as needed
docker compose -f docker-compose.demo.yaml up -d --build
```

The app is then available on <http://localhost:8501>. The Oxigraph store has
no authentication, so its port (7880) only listens on `127.0.0.1`: use it from
the machine itself or through an SSH tunnel
(`ssh -L 7880:127.0.0.1:7880 <server>`). Set `OXIGRAPH_NEXT_BIND=0.0.0.0` to
open it to the network (`OXIGRAPH_BIND` / `FUJI_BIND` in `docker-compose.yaml`). In demo mode (`DEMO=1`)
the **Evaluate a Publication** page can be tried against the precomputed
example results in `example_results/` without any external service calls.
Live evaluations call the three external services; their results stay in the
visitor's session (and can be downloaded as RDF) and are not written to the
triplestore. The RDI pages, Browse Publications and the SPARQL Explorer read
the populated store.

### Local (development)

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OXIGRAPH_URL=http://localhost:7878   # your Oxigraph instance
DEMO=1 streamlit run main.py
```

Without `DEMO=1` the app also offers saving new evaluations to the
triplestore (into the `demo` graph); set `UPLOAD_PASSWORD` (e.g. in a local
`.env`) to enable it.

## License

MIT — see [LICENSE](LICENSE).

## Contributors

- [Jascha Jung](mailto:j.jung@ktbl.de)
