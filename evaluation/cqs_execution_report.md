# Competency Questions Execution Report (RDFLib 7.6.0)

Executed against complete graph `data/raep_kg_rhm.ttl` (`110112` triples, parsed in `6.31 s`).

| CQ | Domain | SPARQL Query | Rows Returned | Execution Time (ms) |
| :--- | :--- | :--- | :---: | :---: |
| **CQ1** | Ontology Coverage | `queries/cq1_class_inventory.sparql` | 10 | 4153.57 |
| **CQ2** | Topology & Failure Impact | `queries/cq2_reservoir_downstream_impact.sparql` | 6 | 3571.99 |
| **CQ3** | Supply Chain Traceability | `queries/cq3_treatment_plant_reach.sparql` | 3 | 1140.57 |
| **CQ4** | Graph Decomposition Audit | `queries/cq4_topological_junctions_hubs.sparql` | 50 | 451.61 |
| **CQ5** | Hydraulic & Elevation Profile | `queries/cq5_gravity_elevation_profile.sparql` | 3 | 130.9 |
| **CQ6** | Territorial Coverage | `queries/cq6_territorial_coverage_standpipes.sparql` | 14 | 2403.49 |
| **CQ7** | Geospatial Interoperability | `queries/cq7_geosparql_wkt_extraction.sparql` | 889 | 901.12 |
| **CQ8** | Semantic Alignment (SAREF4WATR) | `queries/cq8_saref4watr_interop_query.sparql` | 6 | 1346.93 |

## CQ1 Sample Output (`queries/cq1_class_inventory.sparql`)
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/DistributionPoint', '11226']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Neighborhood', '787']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Conduit', '702']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/HydraulicNode', '424']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/JunctionNode', '178']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Municipality', '92']`

## CQ2 Sample Output (`queries/cq2_reservoir_downstream_impact.sparql`)
- `['AMPANENJANANA', '62', '18140.705']`
- `['ILAINDASTRA', '56', '7144.848']`
- `['CHU TAMBOHOBE', '30', '4070.837']`
- `['MAHAMANINA', '28', '4830.343']`
- `['MORTHOMME', '21', '5067.461']`
- `['ROVA', '18', '1674.913']`

## CQ3 Sample Output (`queries/cq3_treatment_plant_reach.sparql`)
- `['TOMBANA', '49', '29133.853']`
- `['VATOSOLA', '13', '7282.779']`
- `['AMBANIMASO', '9', '1021.513']`

## CQ4 Sample Output (`queries/cq4_topological_junctions_hubs.sparql`)
- `['DG27', 'HydraulicNode', 'false', '10', '7', '3', '1171.386']`
- `['DG30', 'HydraulicNode', 'false', '5', '3', '2', '1133.019']`
- `['DG43', 'HydraulicNode', 'false', '5', '4', '1', '1171.766']`
- `['FE14', 'DistributionPoint', 'false', '5', '5', '0', '1103.465']`
- `['FF20', 'HydraulicNode', 'false', '5', '0', '5', '1159.681']`
- `['FF22', 'HydraulicNode', 'false', '5', '3', '2', '1105.689']`

## CQ5 Sample Output (`queries/cq5_gravity_elevation_profile.sparql`)
- `['gravity_z', '568', '137348.141', '13.86434859154929577464788732']`
- `['facility_hierarchy', '72', '14134.577', '-2.739']`
- `['flat', '62', '642.427', '0.0']`

## CQ6 Sample Output (`queries/cq6_territorial_coverage_standpipes.sparql`)
- `['FIANARANTSOA', '9388', '0']`
- `['ANJOMA', '1053', '0']`
- `['BEFETA', '252', '0']`
- `['ANDRAINJATO', '165', '0']`
- `['SAHAMBAVY', '121', '935']`
- `['VOHIPOSA', '94', '0']`

## CQ7 Sample Output (`queries/cq7_geosparql_wkt_extraction.sparql`)
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/WaterTreatmentPlant_3', 'WaterTreatmentPlant', 'AMBANIMASO', 'POINT (47.07474142 -21.46356058)']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/WaterTreatmentPlant_2', 'WaterTreatmentPlant', 'TOMBANA', 'POINT (47.17286811 -21.51599588)']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/WaterTreatmentPlant_1', 'WaterTreatmentPlant', 'VATOSOLA', 'POINT (47.03570743 -21.46383000)']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Reservoir_1', 'Reservoir', 'AMPANENJANANA', 'POINT (47.09049615 -21.46432118)']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Reservoir_6', 'Reservoir', 'CHU TAMBOHOBE', 'POINT (47.08393447 -21.44409370)']`
- `['http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/Reservoir_4', 'Reservoir', 'ILAINDASTRA', 'POINT (47.08166706 -21.44247596)']`

## CQ8 Sample Output (`queries/cq8_saref4watr_interop_query.sparql`)
- `['https://saref.etsi.org/saref4watr/WaterInfrastructure', '12547']`
- `['https://saref.etsi.org/saref4watr/WaterAsset', '11845']`
- `['https://saref.etsi.org/saref4watr/Pipe', '702']`
- `['https://saref.etsi.org/saref4watr/Intake', '8']`
- `['https://saref.etsi.org/saref4watr/Tank', '6']`
- `['https://saref.etsi.org/saref4watr/TreatmentPlant', '3']`
