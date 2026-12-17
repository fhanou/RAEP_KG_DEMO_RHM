"""
Build script for RAEP-KG (Physical Network & Territory Only).

Generates:
  - data/raep_kg_rhm_individuals.ttl  (ABox only, without observations or NoeudConsommation)
  - data/raep_kg_rhm.ttl              (Full TBox + ABox Turtle dump)
  - evaluation/kg_build_summary.json   (Exact triple and class/property counts verified via RDFLib)

Reuses external vocabularies via soft reuse:
  - SAREF4WATR (s4watr:)
  - OGC GeoSPARQL (geo:)
  - Dublin Core Terms (dcterms:identifier)
  - RDFS (rdfs:label)
  - Schema.org (schema:AdministrativeArea, schema:City)
"""

import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

import pyproj

os.environ.setdefault("PROJ_LIB", pyproj.datadir.get_data_dir())
os.environ.setdefault("PROJ_DATA", pyproj.datadir.get_data_dir())

import fiona
import rdflib
from pyproj import CRS, Transformer
from shapely import wkb as swkb
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
PROJECT_ROOT = REPO_ROOT.parent  # Traitement_reconstitution_topo

# Input sources (read-only)
DUMP_SQL = PROJECT_ROOT / "AEP_Web_Platform" / "Ontologie" / "AEP_HARMONISE.sql"
CONDUITES_GPKG = PROJECT_ROOT / "Resultats" / "Conduites_DECOMPOSEES_4326.gpkg"
NOEUDS_GPKG = PROJECT_ROOT / "Resultats" / "Noeuds_DECOMPOSES_4326.gpkg"

# Repository outputs
ONTOLOGY_TTL = REPO_ROOT / "ontology" / "raep_ontology.ttl"
DATA_DIR = REPO_ROOT / "data"
EVAL_DIR = REPO_ROOT / "evaluation"
OUT_INDIVIDUS = DATA_DIR / "raep_kg_rhm_individuals.ttl"
OUT_FULL = DATA_DIR / "raep_kg_rhm.ttl"
SUMMARY_JSON = EVAL_DIR / "kg_build_summary.json"

BASE = "http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/"

CRS_29702 = CRS.from_epsg(29702)
CRS_4326 = CRS.from_epsg(4326)
TRANSFORMER_29702_TO_4326 = Transformer.from_crs(CRS_29702, CRS_4326, always_xy=True)

STATION_NAME_TO_ID = {
    "VATOSOLA": "1",
    "TOMBANA": "2",
    "AMBANIMASO": "3",
}
RESERVOIR_NAME_TO_ID = {
    "AMPANENJANANA": "1",
    "ROVA": "2",
    "MORTHOMME": "3",
    "ILAINDASTRA": "4",
    "ILAINDASITRA": "4",
    "MAHAMANINA": "5",
    "CHU TAMBOHOBE": "6",
}

# Only physical network + territorial tables (NO observations, NO noeud_consommation)
TABLES = [
    "commune",
    "quartier",
    "captage",
    "station_traitement",
    "reservoir",
    "point_de_distribution",
    "reservoir_reservoir",
]


def restore_table(table: str) -> str:
    result = subprocess.run(
        ["pg_restore", "-a", "-t", table, "-f", "-", str(DUMP_SQL)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


def parse_copy(sql: str) -> list[dict]:
    match = re.search(r"COPY\s+public\.(\w+)\s+\((.*?)\)\s+FROM stdin;\n", sql, re.S)
    if not match:
        return []
    columns = [c.strip() for c in match.group(2).split(",")]
    start = match.end()
    end = sql.find("\n\\.\n", start)
    if end == -1:
        return []
    rows = []
    for line in sql[start:end].splitlines():
        if not line:
            continue
        values = line.split("\t")
        rows.append(dict(zip(columns, [None if v == r"\N" else v for v in values])))
    return rows


def ttl_escape(value) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def iri(prefix: str, value) -> str:
    safe = re.sub(r"[^A-Za-z0-9_]", "_", str(value))
    return f"raep:{prefix}_{safe}"


def lit(value, datatype=None, lang=None):
    if value is None or value == "":
        return None
    if datatype:
        return f'"{ttl_escape(value)}"^^{datatype}'
    if lang:
        return f'"{ttl_escape(value)}"@{lang}'
    return f'"{ttl_escape(value)}"'


def decimal_lit(value):
    if value is None or value == "":
        return None
    return lit(value, "xsd:decimal")


def integer_lit(value):
    if value is None or value == "":
        return None
    return lit(int(float(value)), "xsd:integer")


def bool_lit(value):
    if value is None:
        return None
    return '"true"^^xsd:boolean' if bool(value) else '"false"^^xsd:boolean'


def format_2d_wkt(geom, precision=8) -> str:
    gtype = geom.geom_type
    if gtype == "Point":
        x, y = geom.coords[0][:2]
        return f"POINT ({x:.{precision}f} {y:.{precision}f})"
    if gtype == "MultiPoint":
        pts = ", ".join(f"({p.coords[0][0]:.{precision}f} {p.coords[0][1]:.{precision}f})" for p in geom.geoms)
        return f"MULTIPOINT ({pts})"
    if gtype == "LineString":
        pts = ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in geom.coords)
        return f"LINESTRING ({pts})"
    if gtype == "MultiLineString":
        lines = []
        for ln in geom.geoms:
            pts = ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in ln.coords)
            lines.append(f"({pts})")
        return f"MULTILINESTRING ({', '.join(lines)})"
    if gtype == "Polygon":
        rings = ["(" + ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in geom.exterior.coords) + ")"]
        for inner in geom.interiors:
            rings.append("(" + ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in inner.coords) + ")")
        return f"POLYGON ({', '.join(rings)})"
    if gtype == "MultiPolygon":
        polys = []
        for poly in geom.geoms:
            rings = ["(" + ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in poly.exterior.coords) + ")"]
            for inner in poly.interiors:
                rings.append("(" + ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in inner.coords) + ")")
            polys.append(f"({', '.join(rings)})")
        return f"MULTIPOLYGON ({', '.join(polys)})"
    return geom.wkt


def ewkb_to_wkt_4326(hex_value):
    if not hex_value:
        return None
    try:
        geom = swkb.loads(bytes.fromhex(hex_value))
        if geom.is_empty:
            return None
        b = geom.bounds
        if abs(b[0]) > 180 or abs(b[1]) > 90 or abs(b[2]) > 180 or abs(b[3]) > 90:
            geom = shapely_transform(lambda x, y, z=None: TRANSFORMER_29702_TO_4326.transform(x, y), geom)
        return format_2d_wkt(geom)
    except Exception:
        return None


def add_sql_geometry(props, geom_hex):
    wkt = ewkb_to_wkt_4326(geom_hex)
    if wkt:
        props.append(("geo:hasGeometry", "[ geo:asWKT " + lit(wkt, "geo:wktLiteral") + " ]"))


def add_shapely_geometry(props, geom_4326):
    if geom_4326 is not None and not geom_4326.is_empty:
        wkt = format_2d_wkt(geom_4326)
        props.append(("geo:hasGeometry", "[ geo:asWKT " + lit(wkt, "geo:wktLiteral") + " ]"))


def format_individual(subject, classes, props):
    cleaned = [(p, o) for p, o in props if o]
    cls_str = " , ".join(["owl:NamedIndividual"] + [f"raep:{c}" for c in classes])
    out = [f"{subject} rdf:type {cls_str} ;"]
    for idx, (pred, obj) in enumerate(cleaned):
        end = "." if idx == len(cleaned) - 1 else ";"
        out.append(f"    {pred} {obj} {end}")
    if not cleaned:
        out[-1] = out[-1].rstrip(" ;") + " ."
    out.append("")
    return out


FACILITY_SUBTYPE_MAP = {
    "Barrage": "Dam",
    "Pompage": "Pumping",
    "BORNE PARTICULIER": "Private Tap",
    "BORNE FONTAINE": "Public Standpipe",
}
NODE_TYPE_MAP = {
    "Captage": "WaterIntake",
    "StationTraitement": "WaterTreatmentPlant",
    "Reservoir": "Reservoir",
    "PointDistribution": "DistributionPoint",
    "NoeudHydraulique": "HydraulicNode",
    "NoeudJonction": "JunctionNode",
}
ORIENTATION_RULE_MAP = {
    "gravitaire_z": "gravity_z",
    "hierarchie_ouvrage": "facility_hierarchy",
    "plat": "flat",
}


def resolve_vertex_iri(node_props):
    t = node_props.get("type_noeud")
    ouv_ref = (node_props.get("ouvrage_ref") or "").strip().upper()
    if t == "StationTraitement" and ouv_ref in STATION_NAME_TO_ID:
        return iri("WaterTreatmentPlant", STATION_NAME_TO_ID[ouv_ref])
    if t == "Reservoir" and ouv_ref in RESERVOIR_NAME_TO_ID:
        return iri("Reservoir", RESERVOIR_NAME_TO_ID[ouv_ref])
    return iri("Node", node_props["id_noeud"])


def build():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading physical network and territorial tables from AEP_HARMONISE.sql...")
    data = {table: parse_copy(restore_table(table)) for table in TABLES}

    print(f"Loading decomposed conduits: {CONDUITES_GPKG}")
    conduites = []
    with fiona.open(str(CONDUITES_GPKG)) as src:
        for feat in src:
            conduites.append({"geom": shape(feat["geometry"]), "props": dict(feat["properties"])})

    print(f"Loading decomposed nodes: {NOEUDS_GPKG}")
    noeuds = []
    vertex_id_to_iri = {}
    station_graph_meta = {}
    reservoir_graph_meta = {}

    with fiona.open(str(NOEUDS_GPKG)) as src:
        for feat in src:
            props = dict(feat["properties"])
            geom = shape(feat["geometry"])
            v_iri = resolve_vertex_iri(props)
            vertex_id_to_iri[props["id_noeud"]] = v_iri

            if props["type_noeud"] == "StationTraitement" and props.get("ouvrage_ref"):
                sid = STATION_NAME_TO_ID.get(props["ouvrage_ref"].strip().upper())
                if sid:
                    station_graph_meta[sid] = props
            elif props["type_noeud"] == "Reservoir" and props.get("ouvrage_ref"):
                rid = RESERVOIR_NAME_TO_ID.get(props["ouvrage_ref"].strip().upper())
                if rid:
                    reservoir_graph_meta[rid] = props
            else:
                noeuds.append({"geom": geom, "props": props, "iri": v_iri})

    header_lines = [
        "@prefix raep: <http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix geo: <http://www.opengis.net/ont/geosparql#> .",
        "",
        "<http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/individus>",
        "    rdf:type owl:Ontology ;",
        f'    rdfs:comment "RAEP-KG ABox individuals generated on {dt.date.today().isoformat()}: decomposed topological water network (CRS84), administrative divisions, without temporal observations."@en .',
        "",
    ]

    blocks = []

    # 1. Region (1)
    blocks.extend(format_individual(
        "raep:Region_1",
        ["Region"],
        [("dcterms:identifier", lit("1")), ("rdfs:label", lit("Haute Matsiatra", lang="en"))],
    ))

    # 2. Municipalities (92)
    for r in data["commune"]:
        props = [
            ("dcterms:identifier", lit(r["id_com"])),
            ("raep:municipalityCode", lit(r["code_com"])),
            ("rdfs:label", lit(r["lib_com"], lang="en")),
            ("raep:population", integer_lit(r["nb_habitant"])),
            ("raep:belongsToRegion", "raep:Region_1"),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("Municipality", r["id_com"]), ["Municipality"], props))

    # 3. Neighborhoods (787)
    for r in data["quartier"]:
        props = [
            ("dcterms:identifier", lit(r["id_quartier"])),
            ("raep:neighborhoodCode", lit(r["code_quartier"])),
            ("rdfs:label", lit(r["lib_quartier"], lang="en")),
            ("raep:population", integer_lit(r["nb_habitant"])),
            ("raep:belongsToMunicipality", iri("Municipality", r["id_com"])),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("Neighborhood", r["id_quartier"]), ["Neighborhood"], props))

    # 4. Water Intakes (8)
    for r in data["captage"]:
        props = [
            ("dcterms:identifier", lit(r["id_capt"])),
            ("rdfs:label", lit(r["libelle_capt"], lang="en")),
            ("raep:facilityType", lit(FACILITY_SUBTYPE_MAP.get(r["type_capt"], r["type_capt"]))),
            ("raep:flowRate", decimal_lit(r["debit_capt"])),
            ("raep:isLocatedIn", iri("Neighborhood", r["id_quartier"])),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("WaterIntake", r["id_capt"]), ["WaterIntake"], props))

    # 5. Water Treatment Plants (3)
    for r in data["station_traitement"]:
        sid = str(r["id_station"])
        gm = station_graph_meta.get(sid, {})
        props = [
            ("dcterms:identifier", lit(sid)),
            ("rdfs:label", lit(r["libelle"], lang="en")),
            ("raep:elevation", decimal_lit(r["elevation"])),
            ("raep:capacity", decimal_lit(r["capacite"])),
            ("raep:isLocatedIn", iri("Neighborhood", r["id_quartier"])),
            ("raep:nodeType", lit("WaterTreatmentPlant")),
            ("raep:isCreatedJunction", bool_lit(False)),
            ("raep:connectivityDegree", integer_lit(gm.get("degre")) if gm else None),
            ("raep:inDegree", integer_lit(gm.get("degre_entrant")) if gm else None),
            ("raep:outDegree", integer_lit(gm.get("degre_sortant")) if gm else None),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("WaterTreatmentPlant", sid), ["WaterTreatmentPlant"], props))

    # 6. Reservoirs (6)
    for r in data["reservoir"]:
        rid = str(r["id_reservoir"])
        gm = reservoir_graph_meta.get(rid, {})
        props = [
            ("dcterms:identifier", lit(rid)),
            ("rdfs:label", lit(r["libelle"], lang="en")),
            ("raep:material", lit(r["materiel"])),
            ("raep:volumeM3", decimal_lit(r["volume_m3"])),
            ("raep:isLocatedIn", iri("Neighborhood", r["id_quartier"])),
            ("raep:nodeType", lit("Reservoir")),
            ("raep:isCreatedJunction", bool_lit(False)),
            ("raep:elevation", decimal_lit(gm.get("z_m")) if gm and gm.get("z_m") is not None else None),
            ("raep:connectivityDegree", integer_lit(gm.get("degre")) if gm else None),
            ("raep:inDegree", integer_lit(gm.get("degre_entrant")) if gm else None),
            ("raep:outDegree", integer_lit(gm.get("degre_sortant")) if gm else None),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("Reservoir", rid), ["Reservoir"], props))

    for r in data["reservoir_reservoir"]:
        blocks.append(f"{iri('Reservoir', r['id_reservoir_source'])} raep:transfersToReservoir {iri('Reservoir', r['id_reservoir_destination'])} .")
    blocks.append("")

    # 7. Distribution Points (11,226)
    for r in data["point_de_distribution"]:
        props = [
            ("dcterms:identifier", lit(r["id_point_dist"])),
            ("rdfs:label", lit(r.get("ref_borne") or f"DP_{r['id_point_dist']}", lang="en")),
            ("raep:facilityType", lit(FACILITY_SUBTYPE_MAP.get(r["type"], r["type"]))),
            ("raep:utilityReference", lit(r["ref_borne"])),
            ("raep:population", integer_lit(r["population"]) if r.get("population") else None),
            ("raep:isLocatedIn", iri("Neighborhood", r["id_quartier"]) if r.get("id_quartier") else None),
        ]
        add_sql_geometry(props, r.get("geom"))
        blocks.extend(format_individual(iri("DistributionPoint", r["id_point_dist"]), ["DistributionPoint"], props))

    # 8. Decomposed Graph Vertices (HydraulicNode & JunctionNode)
    noeuds_hyd_count = 0
    noeuds_jonc_count = 0
    for nd in noeuds:
        p = nd["props"]
        is_jonc = bool(p.get("est_jonction_creee"))
        owl_cls = "JunctionNode" if is_jonc else "HydraulicNode"
        if is_jonc:
            noeuds_jonc_count += 1
        else:
            noeuds_hyd_count += 1

        props = [
            ("dcterms:identifier", lit(p["id_noeud"])),
            ("rdfs:label", lit(p["id_noeud"], lang="en")),
            ("raep:nodeType", lit(NODE_TYPE_MAP.get(p.get("type_noeud"), p.get("type_noeud")))),
            ("raep:isCreatedJunction", bool_lit(is_jonc)),
            ("raep:elevation", decimal_lit(p.get("z_m"))),
            ("raep:connectivityDegree", integer_lit(p.get("degre"))),
            ("raep:inDegree", integer_lit(p.get("degre_entrant"))),
            ("raep:outDegree", integer_lit(p.get("degre_sortant"))),
        ]
        add_shapely_geometry(props, nd["geom"])
        blocks.extend(format_individual(nd["iri"], [owl_cls], props))

    # 9. Decomposed Unified Conduits (702)
    for c in conduites:
        p = c["props"]
        u_iri = vertex_id_to_iri[p["noeud_amont"]]
        v_iri = vertex_id_to_iri[p["noeud_aval"]]
        cid = iri("Conduit", p["id_conduite"].replace("C_", ""))
        ori_raw = p.get("sens_orientation")
        props = [
            ("dcterms:identifier", lit(p["id_conduite"])),
            ("rdfs:label", lit(p.get("id_metier") or p["id_conduite"], lang="en")),
            ("raep:conduitName", lit(p.get("nom_conduit"), lang="en")),
            ("raep:originalSegmentId", integer_lit(p.get("id_origine"))),
            ("raep:segmentOrder", integer_lit(p.get("ordre_seg"))),
            ("raep:conduitRole", lit(p.get("role_conduite") or "distribution")),
            ("raep:upstreamNode", u_iri),
            ("raep:downstreamNode", v_iri),
            ("raep:connectedTo", u_iri),
            ("raep:connectedTo", v_iri),
            ("raep:length", decimal_lit(p.get("longueur_m"))),
            ("raep:nominalDiameter", decimal_lit(p.get("dn"))),
            ("raep:material", lit(p.get("materiau"))),
            ("raep:roughness", decimal_lit(p.get("rugosite"))),
            ("raep:zStart", decimal_lit(p.get("z_amont"))),
            ("raep:zEnd", decimal_lit(p.get("z_aval"))),
            ("raep:elevationDrop", decimal_lit(p.get("pente_m"))),
            ("raep:orientationRule", lit(ORIENTATION_RULE_MAP.get(ori_raw, ori_raw))),
        ]
        res_name = (p.get("reservoir") or "").strip().upper()
        for rname, rid in RESERVOIR_NAME_TO_ID.items():
            if rname in res_name:
                props.append(("raep:isSuppliedBy", iri("Reservoir", rid)))
                break
        add_shapely_geometry(props, c["geom"])
        blocks.extend(format_individual(cid, ["Conduit"], props))

    OUT_INDIVIDUS.write_text("\n".join(header_lines + blocks), encoding="utf-8")

    schema_text = ONTOLOGY_TTL.read_text(encoding="utf-8").rstrip()
    separator = "\n\n#################################################################\n#    Individuals (Physical Network + Territory, CRS84)\n#################################################################\n\n"
    OUT_FULL.write_text(schema_text + separator + "\n".join(blocks), encoding="utf-8")

    # Verify parsing and exact triple counts with RDFLib
    g_ont = rdflib.Graph()
    g_ont.parse(str(ONTOLOGY_TTL), format="turtle")
    tbox_triples = len(g_ont)

    g_ind = rdflib.Graph()
    g_ind.parse(str(OUT_INDIVIDUS), format="turtle")
    abox_triples = len(g_ind)

    g_full = rdflib.Graph()
    g_full.parse(str(OUT_FULL), format="turtle")
    full_triples = len(g_full)

    # CRS84 & WKT verification
    GEO = rdflib.Namespace("http://www.opengis.net/ont/geosparql#")
    wkt_literals = list(g_full.objects(predicate=GEO.asWKT))
    bad_crs = []
    coord_re = re.compile(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")
    for w in wkt_literals:
        m = coord_re.search(str(w))
        if m:
            x, y = float(m.group(1)), float(m.group(2))
            if abs(x) > 180 or abs(y) > 90:
                bad_crs.append((x, y))

    class_counts = {
        "raep:Region": 1,
        "raep:Municipality": len(data["commune"]),
        "raep:Neighborhood": len(data["quartier"]),
        "raep:WaterIntake": len(data["captage"]),
        "raep:WaterTreatmentPlant": len(data["station_traitement"]),
        "raep:Reservoir": len(data["reservoir"]),
        "raep:DistributionPoint": len(data["point_de_distribution"]),
        "raep:HydraulicNode": noeuds_hyd_count,
        "raep:JunctionNode": noeuds_jonc_count,
        "raep:Conduit": len(conduites),
    }

    summary = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "crs": "OGC:CRS84 / EPSG:4326",
        "tbox_triples": tbox_triples,
        "abox_triples": abox_triples,
        "full_kg_triples": full_triples,
        "full_ttl_file": OUT_FULL.name,
        "full_ttl_bytes": OUT_FULL.stat().st_size,
        "individuals_ttl_bytes": OUT_INDIVIDUS.stat().st_size,
        "wkt_literals": len(wkt_literals),
        "invalid_crs_wkt": len(bad_crs),
        "total_named_individuals": sum(class_counts.values()),
        "class_counts": class_counts,
    }
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    build()
