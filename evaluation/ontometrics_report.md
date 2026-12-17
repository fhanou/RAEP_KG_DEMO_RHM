# OntoMetrics Structural Evaluation — RAEP-KG Ontology (v2.1.0)

| Metric | Value | Notes |
| :--- | :---: | :--- |
| TBox RDF triples | 491 | Parsed from `ontology/raep_ontology.ttl` |
| Domain classes (`raep:`) | 13 | Plus 11 external reused classes (`s4watr:`, `geo:`, `schema:`) |
| Total declared classes | 24 | Domain + soft-reused parent classes |
| Domain object properties (`raep:`) | 15 | Plus 3 reused (`geo:hasGeometry`, `geo:sfWithin`, `geo:sfContains`) |
| Domain datatype properties (`raep:`) | 26 | Plus 2 reused (`dcterms:identifier`, `geo:asWKT`) |
| `rdfs:subClassOf` axioms | 22 | 11 internal + 11 alignment axioms |
| Disjointness axioms | 4 | `owl:AllDisjointClasses` + `owl:disjointWith` |
| Inverse property pairs (`owl:inverseOf`) | 14 | All directional object properties paired |
| Annotation assertion axioms | 237 | Bilingual (`@en` / `@fr`) labels, definitions, FAIR metadata |
| Attribute Richness (AR) | 2.0 | Datatype properties / domain classes |
| Inheritance Richness (IR) | 1.692308 | SubClassOf axioms / domain classes |
| Relationship Richness (RR) | 0.405405 | Object properties / (SubClassOf + Object properties) |
| Class/Relation ratio | 0.206349 | Domain classes / all TBox relations |
