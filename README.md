# RAEP-KG & RAEP-Platform KG: Geospatial Ontology, Reconstructed Network Knowledge Graph, and Web Explorer

[![Ontology & Data: CC BY 4.0](https://img.shields.io/badge/Data%20%26%20Ontology-CC_BY_4.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Code: MIT](https://img.shields.io/badge/Code-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Standards](https://img.shields.io/badge/Standards-OWL%202%20%7C%20SAREF4WATR%20%7C%20GeoSPARQL%20%7C%20SHACL-blue.svg)](https://www.w3.org/TR/owl2-overview/)

**RAEP-KG** is an open resource combining a formal **OWL 2 DL ontology**, a **topologically reconstructed geospatial Knowledge Graph** (`110,112` RDF triples, `13,427` named individuals, `2,322` `OGC:CRS84` geometries), **W3C SHACL / SHACL-SPARQL** validation shapes, **8 Competency Question SPARQL queries (`CQ1`–`CQ8`)**, and an interactive **Web platform** for the drinking water supply networks of the Haute Matsiatra region, Madagascar.

- **Live Web Application:** https://raep-kg-rhm.univ-fianarantsoa.mg
- **Live GeoSPARQL / REST API:** https://raep-kg-rhm-api.univ-fianarantsoa.mg

---

## 1. Repository Structure (Four Synchronized Pillars + Web Platform)

| Pillar | Directory / Files | Description |
| :--- | :--- | :--- |
| **1. Ontology & Specifications** | [`ontology/raep_ontology.ttl`](ontology/raep_ontology.ttl)<br>[`ontology/competency_questions.csv`](ontology/competency_questions.csv)<br>[`schemas/raep_ontology_schema.svg`](schemas/raep_ontology_schema.svg) | Formal OWL 2 ontology (v2.1.0) built with the **LOT (*Linked Open Terms*)** methodology and *soft reuse* of **ETSI SAREF4WATR**, **OGC GeoSPARQL (WGS 84)**, **Schema.org**, **SKOS**, and **DCTERMS**. |
| **2. Validation Schemas** | [`shapes/raep_shapes.ttl`](shapes/raep_shapes.ttl)<br>[`scripts/validate_shacl.py`](scripts/validate_shacl.py) | Declarative W3C SHACL & SHACL-SPARQL constraints (`0 sh:Violation`, `1 sh:Warning`) plus automated anomaly-rejection tests. |
| **3. SPARQL Queries & Algorithms** | [`queries/cq1_class_inventory.sparql`](queries/) … `cq8`<br>[`algorithms/topological_repair_and_decomposition.md`](algorithms/topological_repair_and_decomposition.md)<br>[`evaluation/`](evaluation/) | Reproducible `CQ1`–`CQ8` queries, formal GEOS topological repair & COP30 DEM orientation pseudocode, OntoMetrics, live OOPS!/FOOPS! (`90/100`), and OWL 2 RL consistency reports. |
| **4. Complete Knowledge Graph & Web Platform** | [`data/raep_kg_rhm.ttl`](data/raep_kg_rhm.ttl)<br>[`backend/`](backend/) · [`frontend/`](frontend/) · [`docker-compose.yml`](docker-compose.yml) | Complete materialized Turtle graph (**110,112 triples**, ~7.71 MB, 100% loaded without subsampling) + FastAPI/RDFLib GeoSPARQL engine and React/Leaflet visualizer. |

---

## 2. Exact Knowledge Graph Statistics (`data/raep_kg_rhm.ttl`)

| Module | Ontological Class | Reused Parent (Soft Reuse) | # Instances | Role |
| :--- | :--- | :--- | :---: | :--- |
| **Territory** | `raep:Region` | `schema:AdministrativeArea`, `geo:Feature` | 1 | Haute Matsiatra region (`MultiPolygon` WGS 84) |
| | `raep:Municipality` | `schema:City`, `geo:Feature` | 92 | Urban & rural municipalities (`MultiPolygon` WGS 84) |
| | `raep:Neighborhood` | `raep:AdministrativeEntity`, `geo:Feature` | 787 | Administrative *Fokontany* (`MultiPolygon` WGS 84) |
| **Vertices (`V`)** | `raep:WaterIntake` | `s4watr:Intake`, `geo:Feature` | 8 | Raw-water catchment facilities |
| | `raep:WaterTreatmentPlant` | `s4watr:TreatmentPlant`, `geo:Feature` | 3 | Water treatment plants (Tombana, Vatosola, Ambanimaso) |
| | `raep:Reservoir` | `s4watr:Tank`, `s4watr:StorageAsset` | 6 | Distribution storage tanks |
| | `raep:DistributionPoint` | `s4watr:WaterAsset`, `geo:Feature` | 11,226 | Terminal distribution points (71 standpipes + 11,155 taps) |
| | `raep:HydraulicNode` | `s4watr:WaterAsset`, `geo:Feature` | 424 | Surveyed hydraulic network vertices |
| | `raep:JunctionNode` | `s4watr:WaterAsset`, `geo:Feature` | 178 | Topological junction vertices synthesized at intersections |
| **Edges (`E`)** | `raep:Conduit` | `s4watr:Pipe`, `geo:Feature` | 702 | Elementary directed edges (from 501 active segments, 152.13 km) |
| **Total** | **10 instantiated classes** | | **13,427** | **110,112 RDF triples** (`491` TBox + `109,623` ABox) |

---

## 3. Reproducing Validations & Competency Questions

```bash
pip install -r requirements.txt

# 1. Validate SHACL & SHACL-SPARQL constraints (full graph + synthetic anomaly checks)
python scripts/validate_shacl.py

# 2. Compute OntoMetrics, local pitfall audit, consistency checks, and execute CQ1–CQ8
python scripts/evaluate_ontology_and_cqs.py
```

Detailed outputs are stored in [`evaluation/`](evaluation/).

---

## 4. Running the Web Platform (Docker)

```bash
docker compose up -d --build
# Frontend: http://localhost:4043
# Backend API / GeoSPARQL: http://localhost:4044/docs
```
