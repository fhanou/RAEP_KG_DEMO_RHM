"""
Step 2: CRS correction for the decomposed drinking water network graph.

Transforms Conduites_DECOMPOSEES and Noeuds_DECOMPOSES from projected Laborde Madagascar (EPSG:29702)
to OGC GeoSPARQL-compliant WGS 84 / CRS84 (EPSG:4326, longitude-latitude axis order), preserving
metric lengths (longueur_m) and elevations (z_amont, z_aval, pente_m, z_m) computed in EPSG:29702.
"""

import json
import os
from pathlib import Path

import pyproj
os.environ.setdefault("PROJ_LIB", pyproj.datadir.get_data_dir())
os.environ.setdefault("PROJ_DATA", pyproj.datadir.get_data_dir())

import fiona
from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform as shapely_transform


BASE_DIR = Path(r"D:\Donnees_spatiales\AEP\Traitement_reconstitution_topo")
RES_DIR = BASE_DIR / "Resultats"

EDGES_IN = RES_DIR / "Conduites_DECOMPOSEES.gpkg"
NODES_IN = RES_DIR / "Noeuds_DECOMPOSES.gpkg"

CRS_SRC = CRS.from_epsg(29702)
CRS_DST = CRS.from_epsg(4326)
TRANSFORMER = Transformer.from_crs(CRS_SRC, CRS_DST, always_xy=True)


def reproject_geom(geom):
    return shapely_transform(lambda x, y, z=None: TRANSFORMER.transform(x, y), geom)


def format_wkt_4326(geom, precision=8):
    if geom.geom_type == "Point":
        x, y = geom.coords[0][:2]
        return f"POINT ({x:.{precision}f} {y:.{precision}f})"
    if geom.geom_type == "LineString":
        pts = ", ".join(f"{c[0]:.{precision}f} {c[1]:.{precision}f}" for c in geom.coords)
        return f"LINESTRING ({pts})"
    return geom.wkt


def run():
    # 1. Reproject edges (Conduite)
    edges_out_feats = []
    with fiona.open(str(EDGES_IN)) as src:
        edge_schema = src.schema.copy()
        edge_schema["properties"]["crs_wkt"] = "str:20"
        for feat in src:
            geom_29702 = shape(feat["geometry"])
            geom_4326 = reproject_geom(geom_29702)
            props = dict(feat["properties"])
            props["crs_wkt"] = "CRS84 / EPSG:4326"
            edges_out_feats.append({"geometry": geom_4326, "properties": props})

    # 2. Reproject nodes (NoeudReseau)
    nodes_out_feats = []
    with fiona.open(str(NODES_IN)) as src:
        node_schema = src.schema.copy()
        node_schema["properties"]["lon_4326"] = "float"
        node_schema["properties"]["lat_4326"] = "float"
        for feat in src:
            geom_29702 = shape(feat["geometry"])
            geom_4326 = reproject_geom(geom_29702)
            lon, lat = geom_4326.coords[0][:2]
            props = dict(feat["properties"])
            props["lon_4326"] = round(lon, 8)
            props["lat_4326"] = round(lat, 8)
            nodes_out_feats.append({"geometry": geom_4326, "properties": props})

    # 3. Write GPKG, GeoJSON, and Shapefile outputs in EPSG:4326
    edges_gpkg = RES_DIR / "Conduites_DECOMPOSEES_4326.gpkg"
    nodes_gpkg = RES_DIR / "Noeuds_DECOMPOSES_4326.gpkg"
    edges_geojson = RES_DIR / "Conduites_DECOMPOSEES_4326.geojson"
    nodes_geojson = RES_DIR / "Noeuds_DECOMPOSES_4326.geojson"

    wgs84_wkt = CRS_DST.to_wkt()

    with fiona.open(str(edges_gpkg), "w", driver="GPKG", crs_wkt=wgs84_wkt, schema=edge_schema) as dst:
        for item in edges_out_feats:
            dst.write({"geometry": mapping(item["geometry"]), "properties": item["properties"]})

    with fiona.open(str(nodes_gpkg), "w", driver="GPKG", crs_wkt=wgs84_wkt, schema=node_schema) as dst:
        for item in nodes_out_feats:
            dst.write({"geometry": mapping(item["geometry"]), "properties": item["properties"]})

    edges_fc = {
        "type": "FeatureCollection",
        "name": "Conduites_DECOMPOSEES_4326",
        "features": [
            {"type": "Feature", "geometry": mapping(item["geometry"]), "properties": item["properties"]}
            for item in edges_out_feats
        ],
    }
    nodes_fc = {
        "type": "FeatureCollection",
        "name": "Noeuds_DECOMPOSES_4326",
        "features": [
            {"type": "Feature", "geometry": mapping(item["geometry"]), "properties": item["properties"]}
            for item in nodes_out_feats
        ],
    }
    edges_geojson.write_text(json.dumps(edges_fc, ensure_ascii=False), encoding="utf-8")
    nodes_geojson.write_text(json.dumps(nodes_fc, ensure_ascii=False), encoding="utf-8")

    # Also write Shapefile in EPSG:4326 with <=10 char field names
    edge_shp_schema = {
        "geometry": "LineString",
        "properties": {
            "id_cond": "str:20", "id_orig": "int", "ordre_seg": "int",
            "n_amont": "str:40", "n_aval": "str:40", "long_m": "float:12.3",
            "z_amont": "float:12.3", "z_aval": "float:12.3", "pente_m": "float:12.3",
            "sens_ori": "str:30", "role_cond": "str:20", "id_metier": "str:50",
            "nom_cond": "str:30", "secteur": "int", "dn": "int",
            "materiau": "str:20", "rugosite": "int", "station": "str:80", "reservoir": "str:80",
        },
    }
    node_shp_schema = {
        "geometry": "Point",
        "properties": {
            "id_noeud": "str:40", "type_noeud": "str:30", "est_jonc": "int",
            "degre": "int", "deg_in": "int", "deg_out": "int",
            "z_m": "float:12.3", "demande": "float:12.3", "ouv_ref": "str:80",
            "x_29702": "float:14.4", "y_29702": "float:14.4",
            "lon_4326": "float:14.8", "lat_4326": "float:14.8",
        },
    }
    with fiona.open(str(RES_DIR / "Conduites_DECOMPOSEES_4326.shp"), "w", driver="ESRI Shapefile", crs_wkt=wgs84_wkt, schema=edge_shp_schema, encoding="utf-8") as dst:
        for item in edges_out_feats:
            p = item["properties"]
            dst.write({
                "geometry": mapping(item["geometry"]),
                "properties": {
                    "id_cond": p["id_conduite"], "id_orig": p["id_origine"], "ordre_seg": p["ordre_seg"],
                    "n_amont": p["noeud_amont"], "n_aval": p["noeud_aval"], "long_m": p["longueur_m"],
                    "z_amont": p["z_amont"], "z_aval": p["z_aval"], "pente_m": p["pente_m"],
                    "sens_ori": p["sens_orientation"], "role_cond": p["role_conduite"], "id_metier": p["id_metier"],
                    "nom_cond": p["nom_conduit"], "secteur": p["secteur"], "dn": p["dn"],
                    "materiau": p["materiau"], "rugosite": p["rugosite"], "station": p["station"], "reservoir": p["reservoir"],
                },
            })
    with fiona.open(str(RES_DIR / "Noeuds_DECOMPOSES_4326.shp"), "w", driver="ESRI Shapefile", crs_wkt=wgs84_wkt, schema=node_shp_schema, encoding="utf-8") as dst:
        for item in nodes_out_feats:
            p = item["properties"]
            dst.write({
                "geometry": mapping(item["geometry"]),
                "properties": {
                    "id_noeud": p["id_noeud"], "type_noeud": p["type_noeud"], "est_jonc": p["est_jonction_creee"],
                    "degre": p["degre"], "deg_in": p["degre_entrant"], "deg_out": p["degre_sortant"],
                    "z_m": p["z_m"], "demande": p["demande"], "ouv_ref": p["ouvrage_ref"],
                    "x_29702": p["x_29702"], "y_29702": p["y_29702"],
                    "lon_4326": p["lon_4326"], "lat_4326": p["lat_4326"],
                },
            })

    # Verify bounds
    all_lons = [item["properties"]["lon_4326"] for item in nodes_out_feats]
    all_lats = [item["properties"]["lat_4326"] for item in nodes_out_feats]
    valid_wgs84 = all(45.0 <= x <= 49.0 for x in all_lons) and all(-23.0 <= y <= -20.0 for y in all_lats)
    report = {
        "source_crs": "EPSG:29702",
        "target_crs": "OGC:CRS84 / EPSG:4326",
        "conduites_reprojected": len(edges_out_feats),
        "noeuds_reprojected": len(nodes_out_feats),
        "lon_min": round(min(all_lons), 6),
        "lon_max": round(max(all_lons), 6),
        "lat_min": round(min(all_lats), 6),
        "lat_max": round(max(all_lats), 6),
        "all_coords_valid_madagascar_wgs84": valid_wgs84,
        "sample_edge_wkt": format_wkt_4326(edges_out_feats[0]["geometry"]),
        "sample_node_wkt": format_wkt_4326(nodes_out_feats[0]["geometry"]),
    }
    (RES_DIR / "crs_verification_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
