# FAIR-ER – The FAIR Evaluation Repository

FAIR-ER is a web application and linked-data store for the **FAIR evaluation
of research data**. It assesses datasets by their DOI with three independent
evaluation tools, stores the results as [Data Quality Vocabulary
(DQV)](https://www.w3.org/TR/vocab-dqv/) linked data in an
[OxyGraph](https://github.com/oxigraph/oxigraph) triplestore, and provides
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

- **FAIR Evaluation** — assess one or more datasets by DOI with three
  independent services, compare their scores per FAIR dimension
  (Findability, Accessibility, Interoperability, Reusability), and download
  the results as RDF (Turtle, RDF/XML, N-Triples or JSON-LD).
- **RDI Evaluation** — FAIR scores per research data infrastructure (RDI),
  with metric-level detail, FAIR-principle grouping and cross-service
  agreement analysis.
- **SPARQL Explorer** — query and explore the linked data of the FAIR metrics
  and the evaluated repositories (read-only in demo mode).
- **Service Status** — on-demand reachability check for the three external
  evaluation services.
- **AI Analysis** — ask questions about stored results in natural language;
  the assistant answers by querying the triplestore with SPARQL (hidden in
  demo mode).

## The evaluation services

FAIR-ER aggregates results from three well-established, independent tools.
Each tool tests a set of metrics and scores them from 0 to 1; a FAIR
dimension's score is the average of its metric scores. Because the tools use
different metrics, their results are shown side by side rather than merged
into a single number.

| Service       | Provider                                   | Endpoint                                        |
| ------------- | ------------------------------------------ | ----------------------------------------------- |
| **FAIR-Checker** | France Bioinformatics                   | `https://fair-checker.france-bioinformatique.fr` |
| **FUJI**      | PANGAEA / DFG                              | runs in the local Docker network                |
| **FAIR Champion** | OStrails (successor of the deprecated FES) | `https://tools.ostrails.eu`                    |

## Repository layout

```
fair-er/
├── main.py              # Streamlit entry point (branded shell + navigation)
├── pages/               # Streamlit pages (FAIR Evaluation, RDI, SPARQL, …)
├── fairer/              # application logic (evaluation, DQV building, scores)
├── catalog/             # FAIRagro metric + service vocabulary (Turtle)
├── example_results/     # stored example DQV graphs used by the demo mode
├── data/                # RDI source data (DOI lists, scraped metadata)
├── scripts/             # data-provenance and catalog-builder scripts
├── .streamlit/          # theme configuration
└── static/              # logo + bundled fonts
```

## Running the app

### Docker Compose (demo)

The demo deployment runs the Streamlit app, an OxyGraph store and a local FUJI
instance together:

```sh
cp .env.demo.example .env.demo   # adjust as needed
docker compose -f docker-compose.demo.yaml up -d --build
```

The app is then available on <http://localhost:8501>. In demo mode (`DEMO=1`)
the **FAIR Evaluation** page can be tried against the precomputed example
results in `example_results/` without any external service calls. Live
evaluations call the three external services and store their results in the
triplestore; the RDI datasets and SPARQL data come from that populated store.

### Local (development)

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OXIGRAPH_URL=http://localhost:7878   # your OxyGraph instance
DEMO=1 streamlit run main.py
```

## License

MIT — see [LICENSE](LICENSE).

## Contributors

- [Jascha Jung](mailto:j.jung@ktbl.de)
