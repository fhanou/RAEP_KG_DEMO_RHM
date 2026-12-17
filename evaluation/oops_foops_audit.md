# OOPS!, FOOPS!, and OWL 2 RL Audit — RAEP-KG (v2.1.0)

- **Live OOPS! web scan (`https://oops.linkeddata.es/rest`)**: **0 critical pitfalls** and **0 pitfalls on any `raep:` term** (`P04: 11`, `P08: 16`, `P11: 5`, `P13: 3` strictly affect *soft-reused* external vocabulary stubs; raw RDF report saved in [`oops_scan_report.rdf`](oops_scan_report.rdf)).
- **Live FOOPS! FAIR Validator (`https://foops.linkeddata.es/assessOntologyFile`)**: **`0.90` (`90/100`)** (`RDF1`, `OM1`, `OM2`, `OM4.1`, `OM4.2`, `OM5.1`, `OM5.2`, `FIND1`, `VOC1`–`VOC4`, `VER1` passing; raw JSON report saved in [`foops_report.json`](foops_report.json)).
- **OWL 2 RL Deductive Closure (`OWL-RL 7.1.4 (OWL 2 RL Deductive Closure)`)**:
  - **TBox (`491` -> `1467` inferred triples in `0.429 s`)**: `0` unsatisfiable classes (`owl:Nothing` = `0`).
  - **Full KG (`110112` -> `316279` inferred triples in `133.07 s`)**: `0` unsatisfiable individuals (`owl:Nothing` = `0`), **logically consistent = `True`**.
- **Local FAIR Metadata Checklist (`owl:Ontology`)**: `12/12` required metadata properties present (`owl:versionIRI`, `owl:versionInfo`, `dcterms:title`, `dcterms:description`, `dcterms:creator`, `dcterms:created`, `dcterms:issued`, `dcterms:modified`, `dcterms:publisher`, `dcterms:bibliographicCitation`, `dcterms:license`, `dcterms:source`, `vann:preferredNamespacePrefix`, `vann:preferredNamespaceUri`, `rdfs:label`).
