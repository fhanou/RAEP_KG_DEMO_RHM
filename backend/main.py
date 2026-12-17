import os
import json
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from rdflib import BNode, Graph, Literal, OWL, RDF, RDFS, URIRef
from rdflib.collection import Collection
from pyproj import CRS, Transformer
import shapely.wkt
from shapely.geometry import mapping
from shapely.ops import transform as shapely_transform

app = FastAPI(
    title="RAEP-KG Ontology & GeoSPARQL API",
    description="Dedicated Backend for RAEP-KG Semantic Web & GeoSPARQL exploration (Decomposed Physical Network & Territory, OGC CRS84, SAREF4WATR)",
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ONTOLOGY_DIR = os.path.join(BASE_DIR, "Ontologie")
ONTOLOGY_SCHEMA_PATH = os.path.join(ONTOLOGY_DIR, "ontologie_raep_rhm.ttl")
ONTOLOGY_EXTRAIT_GRAPH_PATH = os.path.join(ONTOLOGY_DIR, "graphe_raep_rhm_protege_extrait.ttl")
ONTOLOGY_FULL_GRAPH_PATH = os.path.join(ONTOLOGY_DIR, "graphe_raep_rhm.ttl")
ONTOLOGY_INDEX_PATH = os.path.join(ONTOLOGY_DIR, "ontology_index.json")

RAEP_PREFIX = "http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/"
GEO_PREFIX = "http://www.opengis.net/ont/geosparql#"
DCTERMS_PREFIX = "http://purl.org/dc/terms/"
S4WATR_PREFIX = "https://saref.etsi.org/saref4watr/"
SCHEMA_PREFIX = "https://schema.org/"

MCD_CLASS_IDS = {
    "raep:Region",
    "raep:Municipality",
    "raep:Neighborhood",
    "raep:WaterIntake",
    "raep:WaterTreatmentPlant",
    "raep:Reservoir",
    "raep:DistributionPoint",
    "raep:HydraulicNode",
    "raep:JunctionNode",
    "raep:Conduit",
}

MCD_CLASS_GROUPS = {
    "group:HydraulicInfrastructure": {
        "label": "Hydraulic Infrastructure (SAREF4WATR / GeoSPARQL)",
        "children": [
            "raep:WaterIntake",
            "raep:WaterTreatmentPlant",
            "raep:Reservoir",
            "raep:DistributionPoint",
            "raep:HydraulicNode",
            "raep:JunctionNode",
            "raep:Conduit",
        ],
    },
    "group:AdministrativeDivisions": {
        "label": "Administrative Divisions (Schema.org / GeoSPARQL)",
        "children": [
            "raep:Region",
            "raep:Municipality",
            "raep:Neighborhood",
        ],
    },
}

MCD_OBJECT_PROPERTY_GROUPS = {
    "group:NetworkTopology": {
        "label": "Network Topology & Hydraulic Flow",
        "children": [
            "raep:upstreamNode",
            "raep:isUpstreamNodeOf",
            "raep:downstreamNode",
            "raep:isDownstreamNodeOf",
            "raep:connectedTo",
            "raep:supplies",
            "raep:isSuppliedBy",
            "raep:transfersToReservoir",
            "raep:receivesTransferFromReservoir",
        ],
    },
    "group:SpatialContainment": {
        "label": "Spatial & Administrative Containment (GeoSPARQL)",
        "children": [
            "geo:hasGeometry",
            "raep:isLocatedIn",
            "raep:containsInfrastructure",
            "raep:belongsToMunicipality",
            "raep:containsNeighborhood",
            "raep:belongsToRegion",
            "raep:containsMunicipality",
        ],
    },
}

MCD_DATA_PROPERTY_GROUPS = {
    "group:ConduitAttributes": {
        "label": "Conduits (Decomposed Edges)",
        "children": [
            "dcterms:identifier",
            "raep:conduitName",
            "raep:conduitRole",
            "raep:originalSegmentId",
            "raep:segmentOrder",
            "raep:length",
            "raep:nominalDiameter",
            "raep:material",
            "raep:roughness",
            "raep:zStart",
            "raep:zEnd",
            "raep:elevationDrop",
            "raep:orientationRule",
            "geo:asWKT",
        ],
    },
    "group:VertexAndFacilityAttributes": {
        "label": "Network Nodes & Facilities",
        "children": [
            "dcterms:identifier",
            "raep:nodeType",
            "raep:isCreatedJunction",
            "raep:elevation",
            "raep:connectivityDegree",
            "raep:inDegree",
            "raep:outDegree",
            "raep:flowRate",
            "raep:capacity",
            "raep:volumeM3",
            "raep:utilityReference",
            "raep:facilityType",
            "geo:asWKT",
        ],
    },
    "group:AdministrativeAttributes": {
        "label": "Administrative Divisions",
        "children": [
            "dcterms:identifier",
            "raep:municipalityCode",
            "raep:neighborhoodCode",
            "raep:population",
            "geo:asWKT",
        ],
    },
}

CLASS_TO_MCD_GROUP = {
    class_id: group["label"]
    for group in MCD_CLASS_GROUPS.values()
    for class_id in group["children"]
}

PROPERTY_LABEL_OVERRIDES = {
    "geo:asWKT": "asWKT (GeoSPARQL CRS84)",
    "geo:hasGeometry": "hasGeometry (GeoSPARQL)",
    "dcterms:identifier": "identifier (Dublin Core)",
}

ONTOLOGY_QUERIES = {
    "classes": {
        "title": "CQ1 — Individuals by class",
        "description": "Counts the 10 domain classes of the decomposed RAEP-KG network and administrative divisions.",
        "sparql": """
            PREFIX raep: <http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/>
            PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
            SELECT ?class (COUNT(DISTINCT ?individual) AS ?count)
            WHERE {
              ?individual rdf:type ?class .
              VALUES ?class {
                raep:Region
                raep:Municipality
                raep:Neighborhood
                raep:WaterIntake
                raep:WaterTreatmentPlant
                raep:Reservoir
                raep:DistributionPoint
                raep:HydraulicNode
                raep:JunctionNode
                raep:Conduit
              }
            }
            GROUP BY ?class
            ORDER BY DESC(?count)
        """,
    },
    "reservoirs_downstream": {
        "title": "CQ2 — Reservoir multi-hop downstream impact",
        "description": "Computes downstream conduit counts and cumulative pipe length reachable from each storage tank.",
        "sparql": """
            PREFIX raep: <http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT ?reservoirName (COUNT(DISTINCT ?conduit) AS ?downstreamConduits) (SUM(?length) AS ?totalLengthM)
            WHERE {
              ?res a raep:Reservoir ;
                   rdfs:label ?reservoirName .
              ?res (^raep:upstreamNode/raep:downstreamNode)* ?node .
              ?conduit a raep:Conduit ;
                       raep:upstreamNode ?node ;
                       raep:length ?length .
            }
            GROUP BY ?reservoirName
            ORDER BY DESC(?downstreamConduits)
        """,
    },
    "treatment_plants": {
        "title": "CQ3 — Treatment plant downstream reach",
        "description": "Traces downstream conduits supplied by each water treatment plant along the oriented graph.",
        "sparql": """
            PREFIX raep: <http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT ?plantName (COUNT(DISTINCT ?conduit) AS ?downstreamConduits) (SUM(?length) AS ?totalLengthM)
            WHERE {
              ?plant a raep:WaterTreatmentPlant ;
                     rdfs:label ?plantName .
              ?plant (^raep:upstreamNode/raep:downstreamNode)* ?node .
              ?conduit a raep:Conduit ;
                       raep:upstreamNode ?node ;
                       raep:length ?length .
            }
            GROUP BY ?plantName
            ORDER BY DESC(?downstreamConduits)
        """,
    },
    "geometries": {
        "title": "CQ7 — GeoSPARQL CRS84 network map",
        "description": "Extracts GeoSPARQL CRS84 geometries for tanks, treatment plants, unified conduits, and junction nodes.",
        "sparql": """
            PREFIX raep: <http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/>
            PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            PREFIX geo: <http://www.opengis.net/ont/geosparql#>
            SELECT ?infrastructure ?type ?name ?wkt
            WHERE {
              ?infrastructure rdf:type ?type ;
                              rdfs:label ?name ;
                              geo:hasGeometry/geo:asWKT ?wkt .
              FILTER (?type IN (raep:Reservoir, raep:WaterTreatmentPlant, raep:Conduit, raep:JunctionNode))
            }
            ORDER BY ?type ?name
        """,
    },
    "saref4watr_interop": {
        "title": "CQ8 — ETSI SAREF4WATR semantic alignment",
        "description": "Queries water assets through RDFS subclass alignments with s4watr:Pipe, s4watr:Tank, s4watr:TreatmentPlant, and s4watr:Intake.",
        "sparql": """
            PREFIX s4watr: <https://saref.etsi.org/saref4watr/>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            SELECT ?sarefClass (COUNT(DISTINCT ?asset) AS ?assetCount)
            WHERE {
              VALUES ?sarefClass {
                s4watr:WaterInfrastructure
                s4watr:WaterAsset
                s4watr:Pipe
                s4watr:Intake
                s4watr:Tank
                s4watr:TreatmentPlant
              }
              ?raepClass rdfs:subClassOf* ?sarefClass .
              ?asset a ?raepClass ;
                     dcterms:identifier ?id .
            }
            GROUP BY ?sarefClass
            ORDER BY DESC(?assetCount)
        """,
    },
}

_ontology_graph_cache = {"mtime": None, "graph": None}
_ontology_schema_cache = {"mtime": None, "graph": None}
_ontology_index_cache = {"mtime": None, "data": None}

class SparqlRequest(BaseModel):
    query: str

def get_ontology_graph():
    path_to_load = None
    if os.path.exists(ONTOLOGY_EXTRAIT_GRAPH_PATH):
        path_to_load = ONTOLOGY_EXTRAIT_GRAPH_PATH
    elif os.path.exists(ONTOLOGY_FULL_GRAPH_PATH):
        path_to_load = ONTOLOGY_FULL_GRAPH_PATH
    elif os.path.exists(ONTOLOGY_SCHEMA_PATH):
        path_to_load = ONTOLOGY_SCHEMA_PATH

    if not path_to_load:
        raise HTTPException(status_code=404, detail="Ontology graph not found in Ontologie directory.")

    mtime = os.path.getmtime(path_to_load)
    if _ontology_graph_cache["graph"] is None or _ontology_graph_cache["mtime"] != mtime:
        graph = Graph()
        graph.parse(path_to_load, format="turtle")
        _ontology_graph_cache["graph"] = graph
        _ontology_graph_cache["mtime"] = mtime
    return _ontology_graph_cache["graph"]

def get_ontology_schema_graph():
    path_to_load = None
    if os.path.exists(ONTOLOGY_SCHEMA_PATH):
        path_to_load = ONTOLOGY_SCHEMA_PATH
    elif os.path.exists(ONTOLOGY_EXTRAIT_GRAPH_PATH):
        path_to_load = ONTOLOGY_EXTRAIT_GRAPH_PATH
    elif os.path.exists(ONTOLOGY_FULL_GRAPH_PATH):
        path_to_load = ONTOLOGY_FULL_GRAPH_PATH

    if not path_to_load:
        raise HTTPException(status_code=404, detail="Ontology schema file not found.")

    mtime = os.path.getmtime(path_to_load)
    if _ontology_schema_cache["graph"] is None or _ontology_schema_cache["mtime"] != mtime:
        graph = Graph()
        graph.parse(path_to_load, format="turtle")
        _ontology_schema_cache["graph"] = graph
        _ontology_schema_cache["mtime"] = mtime
    return _ontology_schema_cache["graph"]

def get_ontology_index():
    if not os.path.exists(ONTOLOGY_INDEX_PATH):
        return {}
    mtime = os.path.getmtime(ONTOLOGY_INDEX_PATH)
    if _ontology_index_cache["data"] is None or _ontology_index_cache["mtime"] != mtime:
        with open(ONTOLOGY_INDEX_PATH, "r", encoding="utf-8") as handle:
            _ontology_index_cache["data"] = json.load(handle)
            _ontology_index_cache["mtime"] = mtime
    return _ontology_index_cache["data"]

def compact_uri(value):
    text = str(value)
    if text.startswith(RAEP_PREFIX):
        return "raep:" + text[len(RAEP_PREFIX):]
    if text.startswith(GEO_PREFIX):
        return "geo:" + text[len(GEO_PREFIX):]
    if text.startswith(DCTERMS_PREFIX):
        return "dcterms:" + text[len(DCTERMS_PREFIX):]
    if text.startswith(S4WATR_PREFIX):
        return "s4watr:" + text[len(S4WATR_PREFIX):]
    if text.startswith(SCHEMA_PREFIX):
        return "schema:" + text[len(SCHEMA_PREFIX):]
    return text

def rdf_value_to_json(value):
    if value is None:
        return None
    if isinstance(value, Literal):
        py_value = value.toPython()
        if isinstance(py_value, (int, float)):
            return py_value
        return str(py_value)
    return compact_uri(value)

def label_for(graph: Graph, resource, preferred_lang: str = "en"):
    for lbl in graph.objects(resource, RDFS.label):
        if isinstance(lbl, Literal) and lbl.language == preferred_lang:
            return str(lbl)
    label = graph.value(resource, RDFS.label)
    if label:
        return str(label)
    return compact_uri(resource).split(":")[-1]

def entity_item(graph: Graph, resource):
    return {
        "id": compact_uri(resource),
        "label": label_for(graph, resource),
        "iri": str(resource),
    }

def format_schema_term(graph: Graph, term):
    if isinstance(term, BNode):
        union_list = graph.value(term, OWL.unionOf)
        if union_list:
            members = [compact_uri(m) for m in Collection(graph, union_list)]
            return " ∪ ".join(members)
    return compact_uri(term)

def list_subjects(graph: Graph, rdf_type):
    items = [entity_item(graph, subject) for subject in graph.subjects(RDF.type, rdf_type) if isinstance(subject, URIRef)]
    return sorted(items, key=lambda item: item["label"].lower())

def ontology_class_tree(graph: Graph, class_counts=None):
    class_counts = class_counts or {}
    classes = {
        item["id"]: item
        for item in list_subjects(graph, OWL.Class)
        if item["id"] in MCD_CLASS_IDS
    }
    grouped_classes = []
    for group_id, group in MCD_CLASS_GROUPS.items():
        children = [class_id for class_id in group["children"] if class_id in classes]
        grouped_classes.append({
            "id": group_id,
            "label": group["label"],
            "iri": "",
            "parents": [],
            "individual_count": sum(class_counts.get(class_id, 0) for class_id in children),
            "is_group": True,
        })
        for class_id in children:
            item = dict(classes[class_id])
            res_uri = URIRef(item["iri"])
            ext_parents = [
                compact_uri(p) for p in graph.objects(res_uri, RDFS.subClassOf)
                if isinstance(p, URIRef) and not str(p).startswith(RAEP_PREFIX)
            ]
            item["parents"] = [group_id] + ext_parents
            item["individual_count"] = class_counts.get(class_id, 0)
            item["is_group"] = False
            grouped_classes.append(item)
    return grouped_classes

def ontology_property_items(graph: Graph, rdf_type, groups, data_graph: Optional[Graph] = None):
    props = {}
    search_graph = data_graph if data_graph is not None else graph
    for prop in graph.subjects(RDF.type, rdf_type):
        if not isinstance(prop, URIRef):
            continue
        item = entity_item(graph, prop)
        item["label"] = PROPERTY_LABEL_OVERRIDES.get(item["id"], item["label"])
        item["domain"] = [format_schema_term(graph, value) for value in graph.objects(prop, RDFS.domain)]
        item["range"] = [format_schema_term(graph, value) for value in graph.objects(prop, RDFS.range)]
        item["usage_count"] = sum(1 for _ in search_graph.triples((None, prop, None)))
        props[item["id"]] = item

    grouped_props = []
    for group_id, group in groups.items():
        children = [prop_id for prop_id in group["children"] if prop_id in props]
        grouped_props.append({
            "id": group_id,
            "label": group["label"],
            "iri": "",
            "parents": [],
            "usage_count": sum(props[prop_id]["usage_count"] for prop_id in children),
            "is_group": True,
        })
        for prop_id in children:
            item = dict(props[prop_id])
            item["id"] = f"{group_id}/{prop_id}"
            item["property_id"] = prop_id
            item["parents"] = [group_id]
            item["is_group"] = False
            grouped_props.append(item)
    return grouped_props

def is_wkt_string(val):
    if not isinstance(val, str):
        return False
    upper = val.strip().upper()
    return any(upper.startswith(prefix) for prefix in [
        "POINT", "LINESTRING", "MULTILINESTRING", "POLYGON", "MULTIPOLYGON", "GEOMETRYCOLLECTION"
    ])

def extract_geojson_from_sparql_results(graph: Graph, rows: list, columns: list):
    features = []
    bounds = None
    transformer = Transformer.from_crs(CRS.from_epsg(29702), CRS.from_epsg(4326), always_xy=True)
    entity_geom_cache = {}

    GEO_HAS_GEOMETRY = URIRef("http://www.opengis.net/ont/geosparql#hasGeometry")
    GEO_AS_WKT = URIRef("http://www.opengis.net/ont/geosparql#asWKT")

    def get_wkt_for_uri(uri_str):
        if uri_str in entity_geom_cache:
            return entity_geom_cache[uri_str]
        full_uri = uri_str
        if uri_str.startswith("raep:"):
            full_uri = RAEP_PREFIX + uri_str[5:]
        try:
            res_ref = URIRef(full_uri)
            wkt_val = graph.value(res_ref, GEO_AS_WKT)
            if not wkt_val:
                geom_node = graph.value(res_ref, GEO_HAS_GEOMETRY)
                if geom_node:
                    wkt_val = graph.value(geom_node, GEO_AS_WKT)
            res = str(wkt_val) if wkt_val else None
            entity_geom_cache[uri_str] = res
            return res
        except Exception:
            entity_geom_cache[uri_str] = None
            return None

    for row_idx, row in enumerate(rows):
        wkt_str = None
        for col in columns:
            val = row.get(col)
            if is_wkt_string(val):
                wkt_str = val
                break

        if not wkt_str:
            for col in columns:
                val = row.get(col)
                if isinstance(val, str) and (val.startswith("raep:") or val.startswith("http")):
                    cand = get_wkt_for_uri(val)
                    if cand:
                        wkt_str = cand
                        break

        if not wkt_str:
            continue

        try:
            geom = shapely.wkt.loads(wkt_str)
            if geom.is_empty:
                continue

            sample_coord = None
            if geom.geom_type == "Point":
                sample_coord = geom.coords[0]
            elif geom.geom_type in ("LineString", "MultiPoint"):
                sample_coord = geom.coords[0] if len(geom.coords) > 0 else None
            elif geom.geom_type in ("MultiLineString", "Polygon"):
                sample_coord = geom.geoms[0].coords[0] if len(geom.geoms) > 0 else None

            if sample_coord and (abs(sample_coord[0]) > 1000 or abs(sample_coord[1]) > 1000):
                geom_wgs84 = shapely_transform(transformer.transform, geom)
            else:
                geom_wgs84 = geom

            minx, miny, maxx, maxy = geom_wgs84.bounds
            if bounds is None:
                bounds = [minx, miny, maxx, maxy]
            else:
                bounds = [
                    min(bounds[0], minx),
                    min(bounds[1], miny),
                    max(bounds[2], maxx),
                    max(bounds[3], maxy),
                ]

            clean_props = {}
            for k, v in row.items():
                if is_wkt_string(v):
                    clean_props[k] = f"{v[:30]}..." if len(str(v)) > 30 else v
                else:
                    clean_props[k] = v

            features.append({
                "type": "Feature",
                "id": row_idx,
                "geometry": mapping(geom_wgs84),
                "properties": clean_props,
            })
        except Exception:
            continue

    geojson = {
        "type": "FeatureCollection",
        "features": features,
    } if features else None

    return geojson, bounds

def execute_sparql(query_text: str):
    normalized = query_text.strip().lower()
    if not normalized:
        raise HTTPException(status_code=400, detail="The SPARQL query is empty.")
    if not normalized.startswith("prefix") and not normalized.startswith("select"):
        raise HTTPException(status_code=400, detail="Only SELECT queries are authorized.")
    if any(k in normalized for k in ["construct", "insert", "delete", "drop", "clear"]):
        raise HTTPException(status_code=400, detail="Only read-only SELECT queries are authorized.")

    graph = get_ontology_graph()
    result = graph.query(query_text)
    if not getattr(result, "vars", None):
        raise HTTPException(status_code=400, detail="The query must return a SELECT tabular result.")
    columns = [str(var) for var in result.vars]
    rows = []
    for row in result:
        rows.append({
            columns[index]: rdf_value_to_json(value)
            for index, value in enumerate(row)
        })
        # Aucun plafond arbitraire : tous les resultats sont retournes

    geojson, bounds = extract_geojson_from_sparql_results(graph, rows, columns)
    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "geojson": jsonable_encoder(geojson) if geojson else None,
        "bounds": bounds,
    }

def run_ontology_query(query_id: str):
    query = ONTOLOGY_QUERIES.get(query_id)
    if not query:
        raise HTTPException(status_code=404, detail="Unknown ontology query.")
    sparql_res = execute_sparql(query["sparql"])
    return {
        "id": query_id,
        "title": query["title"],
        "description": query["description"],
        **sparql_res,
    }

# ==================== API ROUTES ====================

@app.get("/")
def read_root():
    return {
        "service": "RAEP-KG Ontology Platform API",
        "status": "online",
        "endpoints": [
            "/api/ontology/summary",
            "/api/ontology/entities",
            "/api/ontology/sparql"
        ]
    }

@app.get("/api/ontology/summary")
async def ontology_summary():
    index = get_ontology_index()
    class_counts = index.get("class_counts", [])
    display_graph_path = (
        ONTOLOGY_EXTRAIT_GRAPH_PATH
        if os.path.exists(ONTOLOGY_EXTRAIT_GRAPH_PATH)
        else (ONTOLOGY_FULL_GRAPH_PATH if os.path.exists(ONTOLOGY_FULL_GRAPH_PATH) else ONTOLOGY_SCHEMA_PATH)
    )
    total_triples = index.get("triple_count")
    if not total_triples:
        graph = get_ontology_graph()
        total_triples = len(graph)

    return {
        "graph_file": display_graph_path,
        "triple_count": total_triples,
        "loaded_triple_count": len(get_ontology_graph()),
        "graph_size_bytes": os.path.getsize(display_graph_path) if os.path.exists(display_graph_path) else 0,
        "generated_at": index.get("generated_at"),
        "queries": [
            {
                "id": query_id,
                "title": query["title"],
                "description": query["description"],
            }
            for query_id, query in ONTOLOGY_QUERIES.items()
        ],
        "class_counts": class_counts,
    }

@app.get("/api/ontology/query/{query_id}")
async def ontology_query(query_id: str):
    return run_ontology_query(query_id)

@app.get("/api/ontology/entities")
async def ontology_entities():
    graph = get_ontology_schema_graph()
    data_graph = get_ontology_graph()
    index = get_ontology_index()
    class_counts = {
        item["classe"]: int(item.get("nombre", 0))
        for item in index.get("class_counts", [])
    }
    return {
        "classes": ontology_class_tree(graph, class_counts),
        "object_properties": ontology_property_items(graph, OWL.ObjectProperty, MCD_OBJECT_PROPERTY_GROUPS, data_graph),
        "data_properties": ontology_property_items(graph, OWL.DatatypeProperty, MCD_DATA_PROPERTY_GROUPS, data_graph),
        "individuals_by_class": index.get("individuals_by_class", []),
    }

@app.post("/api/ontology/sparql")
async def ontology_sparql(request: SparqlRequest):
    return execute_sparql(request.query)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
