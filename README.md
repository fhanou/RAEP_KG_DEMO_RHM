# RAEP-Platform KG: Geospatial Exploration and Querying of Drinking Water Supply Networks, Haute Matsiatra, Madagascar

This repository contains the source code of the **RAEP-Platform KG** web application for exploring, validating, and querying the **formal OWL 2 ontology and decomposed physical drinking water supply network knowledge graph** in the Haute Matsiatra region, Madagascar.

The platform integrates **OWL 2**, **ETSI SAREF4WATR** (soft reuse), **OGC GeoSPARQL (CRS84)**, **Dublin Core Terms**, and **Schema.org** to serve the complete **110,105-triple** knowledge graph (`13,427` named individuals across `10` domain classes) through a FastAPI SPARQL engine and a React/Leaflet interactive interface.

---

## Key Features

### 1. Semantic Exploration of the Ontology and Network Graph
* **Taxonomy and standard alignment browsing:** hierarchical navigation across **Hydraulic Infrastructure** (`Captage` / Water Intake, `StationTraitement` / Treatment Plant, `Reservoir` / Storage Tank, `PointDistribution` / Distribution Point, `NoeudHydraulique` / Hydraulic Node, `NoeudJonction` / Topological Junction Node, and unified `Conduite` / Conduit) and **Administrative Divisions** (`Region`, `Commune` / Municipality, `Quartier` / District).
* **Detailed property inspection:** live usage counts computed over the full 110,105-triple graph, domains, ranges, inverse property links, and external parent alignments (`s4watr:Pipe`, `s4watr:Tank`, `s4watr:TreatmentPlant`, `s4watr:Intake`, `geo:Feature`, `schema:AdministrativeArea`).
* **Interactive conceptual schema:** draggable vector diagram highlighting internal classes, graph decomposition edges (`noeudAmont` / `noeudAval`), and soft-reused standards.

### 2. GeoSPARQL Querying & CRS84 Map Visualization
* **SPARQL / GeoSPARQL console:** interactive editor plus one-click **Competency Question presets** (`CQ1` Class Inventory, `CQ2` Reservoir Multi-Hop Downstream Impact, `CQ3` Treatment Plant Reach, `CQ7` GeoSPARQL CRS84 Map, `CQ8` ETSI SAREF4WATR Semantic Alignment).
* **Native OGC CRS84 (`EPSG:4326`) geometries:** 2,322 WKT literals rendered directly on Leaflet with symbology by infrastructure type and CSV export.

---

## Repository Structure

```text
RAEP_KG_Platform/
├── backend/
│   ├── main.py                              # FastAPI REST & SPARQL engine (loads full 110,105-triple graph)
│   ├── requirements.txt                     # Python dependencies
│   ├── Dockerfile
│   └── Ontologie/
│       ├── ontologie_raep_rhm.ttl           # OWL 2 ontology (soft reuse + FAIR metadata)
│       ├── graphe_raep_rhm.ttl              # Complete Knowledge Graph (110,105 triples, CRS84)
│       ├── ontology_index.json              # Precomputed index (10 classes, 13,427 individuals)
│       └── requetes_demo_raep.sparql        # Competency queries (CQ1–CQ8)
├── frontend/
│   └── src/
│       └── pages/Ontologie.jsx              # Ontology explorer, SPARQL workbench & Leaflet CRS84 map
└── docker-compose.yml                       # Multi-container orchestration (backend: 4044, frontend: 4043)
```

---

## Deployment

```bash
docker compose up --build
```
* Web Application: `http://localhost:4043`
* Backend API & Swagger Docs: `http://localhost:4044/docs`
