"""
Decompose snapped drinking water supply conduits into an explicit node-edge topological graph G = (V, E).

Step 1 of technical pipeline:
- Splits parent conduits (Conduites_STABLE_SNAP_V5_GLOBAL.shp) at all interior pipe-pipe intersections
  and at interior hydraulic nodes (_nodes.shp).
- Materializes explicit graph vertices V (existing hydraulic/ouvrage nodes + newly created NoeudJonction)
  and elementary unified edges E (Conduite) with noeud_amont, noeud_aval, longueur_m, z_amont, z_aval,
  pente_m, sens_orientation, role_conduite, etc.
- Outputs GeoPackage (.gpkg), Shapefile (.shp), GeoJSON (.geojson in EPSG:29702), and a JSON report.
"""

import json
import math
import os
import subprocess
from collections import defaultdict
from pathlib import Path

import fiona
from pyproj import CRS, Transformer
from shapely.geometry import LineString, MultiPoint, Point, mapping, shape
from shapely.ops import substring
from shapely.strtree import STRtree


BASE_DIR = Path(r"D:\Donnees_spatiales\AEP\Traitement_reconstitution_topo")
PIPES_IN = BASE_DIR / "Resultats" / "Conduites_STABLE_SNAP_V5_GLOBAL.shp"
NODES_IN = BASE_DIR / "Resultats" / "Conduites_STABLE_SNAP_V5_GLOBAL_nodes.shp"
REF_GEOJSON_DIR = BASE_DIR / "AEP_Web_Platform" / "backend" / "Fichier_geojson"
OUT_DIR = BASE_DIR / "Resultats"
DEM_PATH = Path(r"D:\Donnees_spatiales\AEP\Reconstitution_topologique\DEM_SRTM\rasters_COP30\output_hh.tif")
GDAL_ALLOC = Path(r"C:\Program Files\QGIS 3.40.0\bin\gdallocationinfo.exe")


def sample_dem_elevations_29702(points_xy):
    """Sample COP30 30m DEM elevations (meters) for a list of (x_29702, y_29702) coordinates."""
    if not points_xy or not DEM_PATH.exists() or not GDAL_ALLOC.exists():
        return [None] * len(points_xy)
    transformer = Transformer.from_crs(CRS.from_epsg(29702), CRS.from_epsg(4326), always_xy=True)
    stdin_lines = []
    for x, y in points_xy:
        lon, lat = transformer.transform(x, y)
        stdin_lines.append(f"{lon:.10f} {lat:.10f}")
    proc = subprocess.run(
        [str(GDAL_ALLOC), "-valonly", "-wgs84", str(DEM_PATH)],
        input="\n".join(stdin_lines) + "\n",
        capture_output=True,
        text=True,
    )
    vals = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            vals.append(float(line))
        except ValueError:
            vals.append(None)
    if len(vals) != len(points_xy):
        return [None] * len(points_xy)
    return vals


def as_float(val):
    if val is None:
        return None
    try:
        v = float(val)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def extract_points(geom):
    if geom.is_empty:
        return []
    gtype = geom.geom_type
    if gtype == "Point":
        return [geom]
    if gtype == "MultiPoint":
        return list(geom.geoms)
    if gtype == "LineString":
        coords = list(geom.coords)
        return [Point(coords[0]), Point(coords[-1])] if len(coords) >= 2 else []
    if gtype in ("MultiLineString", "GeometryCollection"):
        pts = []
        for g in geom.geoms:
            pts.extend(extract_points(g))
        return pts
    return []


def load_reference_ouvrages():
    ouvrages = []
    configs = [
        ("Station_de_traitement", "StationTraitement", ["Elevation", "ELEVATION"]),
        ("Reservoir", "Reservoir", ["Cote_radie", "Elevation", "ELEVATION"]),
        ("Borne_fontaine", "PointDistribution", ["Elevation", "ELEVATION"]),
    ]
    if not REF_GEOJSON_DIR.is_dir():
        return ouvrages
    for fname in os.listdir(REF_GEOJSON_DIR):
        if not fname.lower().endswith(".geojson"):
            continue
        matched = None
        for pat, otype, alt_keys in configs:
            if pat.lower() in fname.lower():
                matched = (otype, alt_keys)
                break
        if not matched:
            continue
        otype, alt_keys = matched
        with open(REF_GEOJSON_DIR / fname, "r", encoding="utf-8") as f:
            data = json.load(f)
        for feat in data.get("features", []):
            geom = shape(feat.get("geometry"))
            if geom.geom_type != "Point":
                continue
            props = feat.get("properties") or {}
            oid = props.get("ID") or props.get("ID_Noeud") or props.get("ogc_fid")
            alt = None
            for k in alt_keys:
                alt = as_float(props.get(k))
                if alt is not None:
                    break
            ouvrages.append({
                "id": str(oid).strip() if oid is not None else None,
                "type": otype,
                "geom": geom,
                "alt": alt,
            })
    return ouvrages


def connected_components_from_edges(edge_pairs, all_nodes):
    adj = defaultdict(set)
    for u, v in edge_pairs:
        adj[u].add(v)
        adj[v].add(u)
    visited = set()
    comps = []
    for n in all_nodes:
        if n in visited:
            continue
        stack = [n]
        comp = []
        visited.add(n)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nb in adj[cur]:
                if nb not in visited:
                    visited.add(nb)
                    stack.append(nb)
        comps.append(comp)
    return comps


def decompose_network(
    pipes_path=PIPES_IN,
    nodes_path=NODES_IN,
    out_dir=OUT_DIR,
    split_tol=0.05,
    vertex_tol=0.05,
    ouvrage_tol=10.0,
):
    print(f"Loading conduits from: {pipes_path}")
    pipes = []
    degenerate_valves = []
    with fiona.open(str(pipes_path)) as src:
        pipes_crs = src.crs
        pipes_crs_wkt = src.crs_wkt
        for idx, feat in enumerate(src):
            geom = shape(feat["geometry"])
            props = dict(feat["properties"])
            if geom.geom_type != "LineString" or geom.length < split_tol:
                degenerate_valves.append({
                    "idx": idx,
                    "id": props.get("ID"),
                    "length": round(geom.length, 4) if geom else 0.0,
                })
                continue
            pipes.append({
                "idx": idx,
                "geom": geom,
                "props": props,
            })
    print(f"Loaded {len(pipes)} valid parent conduits ({len(degenerate_valves)} zero-length/degenerate records excluded).")

    nodes_in = []
    with fiona.open(str(nodes_path)) as src:
        for feat in src:
            geom = shape(feat["geometry"])
            if geom.geom_type == "Point":
                nodes_in.append({
                    "geom": geom,
                    "props": dict(feat["properties"]),
                    "id": feat["properties"].get("ID_Noeud"),
                    "alt": as_float(feat["properties"].get("alt1") or feat["properties"].get("Elevation")),
                    "demande": as_float(feat["properties"].get("Demande")),
                })
    print(f"Loaded {len(nodes_in)} input nodes.")

    ouvrages = load_reference_ouvrages()
    print(f"Loaded {len(ouvrages)} reference ouvrages.")

    # Spatial indices
    pipe_geoms = [p["geom"] for p in pipes]
    pipe_tree = STRtree(pipe_geoms)
    node_geoms = [n["geom"] for n in nodes_in]
    node_tree = STRtree(node_geoms) if node_geoms else None

    # Step 1: Collect interior split points per parent conduit
    split_records = []
    total_pipe_intersections = 0
    total_interior_node_splits = 0

    for i, pipe in enumerate(pipes):
        geom = pipe["geom"]
        length = geom.length
        candidates = {}  # linear_pos -> (Point, source_kind, alt_hint)

        # 1a. Pipe-to-pipe intersections (crossings and T-junctions)
        for j in pipe_tree.query(geom.buffer(split_tol)):
            j = int(j)
            if j == i:
                continue
            other = pipe_geoms[j]
            if not geom.intersects(other) and geom.distance(other) > split_tol:
                continue
            inter = geom.intersection(other)
            pts = extract_points(inter)
            if not pts and geom.distance(other) <= split_tol:
                # Near-touch T-junction within tolerance
                other_start = Point(other.coords[0])
                other_end = Point(other.coords[-1])
                for ep in (other_start, other_end):
                    if geom.distance(ep) <= split_tol:
                        pts.append(ep)
            for pt in pts:
                s = geom.project(pt)
                if split_tol < s < length - split_tol:
                    candidates[round(s, 3)] = (Point(geom.interpolate(s).coords[0]), "pipe_intersection", None)
                    total_pipe_intersections += 1

        # 1b. Interior hydraulic nodes
        if node_tree is not None:
            for k in node_tree.query(geom.buffer(split_tol)):
                k = int(k)
                nd = nodes_in[k]
                if geom.distance(nd["geom"]) <= split_tol:
                    s = geom.project(nd["geom"])
                    if split_tol < s < length - split_tol:
                        candidates[round(s, 3)] = (nd["geom"], "interior_node", nd["alt"])
                        total_interior_node_splits += 1

        # Deduplicate split distances within vertex_tol
        sorted_s = sorted(candidates.keys())
        filtered_splits = []
        for s in sorted_s:
            if not filtered_splits or abs(s - filtered_splits[-1][0]) > vertex_tol:
                pt, kind, alt_hint = candidates[s]
                filtered_splits.append((s, pt, kind, alt_hint))

        # Slice pipe into elementary segments
        props = pipe["props"]
        parent_num = props.get("Numero")
        parent_num = int(parent_num) if parent_num is not None else (i + 1)
        z_start_parent = as_float(props.get("Z_debut"))
        z_end_parent = as_float(props.get("Z_fin"))

        breaks = [(0.0, Point(geom.coords[0]), "endpoint", z_start_parent)]
        breaks.extend(filtered_splits)
        breaks.append((length, Point(geom.coords[-1]), "endpoint", z_end_parent))

        for seg_idx in range(len(breaks) - 1):
            s0, pt0, k0, a0 = breaks[seg_idx]
            s1, pt1, k1, a1 = breaks[seg_idx + 1]
            if s1 - s0 < vertex_tol:
                continue

            sub_geom = substring(geom, s0, s1)
            if sub_geom.geom_type != "LineString" or len(sub_geom.coords) < 2:
                continue

            coords = list(sub_geom.coords)
            coords[0] = (pt0.x, pt0.y)
            coords[-1] = (pt1.x, pt1.y)
            seg_geom = LineString(coords)
            if seg_geom.length < vertex_tol:
                continue

            # Interpolate altitude if missing
            z0 = a0
            if z0 is None and z_start_parent is not None and z_end_parent is not None and length > 0:
                z0 = z_start_parent + (s0 / length) * (z_end_parent - z_start_parent)
            z1 = a1
            if z1 is None and z_start_parent is not None and z_end_parent is not None and length > 0:
                z1 = z_start_parent + (s1 / length) * (z_end_parent - z_start_parent)

            split_records.append({
                "parent_num": parent_num,
                "ordre_seg": seg_idx + 1,
                "nb_sub_parent": len(breaks) - 1,
                "geom": seg_geom,
                "props": props,
                "z_start": z0,
                "z_end": z1,
                "start_kind": k0,
                "end_kind": k1,
            })

    print(f"Decomposed {len(pipes)} pipes into {len(split_records)} elementary segments.")
    print(f"  - Interior pipe-pipe split events: {total_pipe_intersections}")
    print(f"  - Interior node split events: {total_interior_node_splits}")

    # Step 2: Build unified vertex set V (cluster endpoints within vertex_tol)
    vertices = []  # list of dicts

    def get_or_create_vertex(pt: Point, z_hint=None):
        for v in vertices:
            if pt.distance(v["geom"]) <= vertex_tol:
                if v["z_m"] is None and z_hint is not None:
                    v["z_m"] = z_hint
                return v["idx"]
        v_idx = len(vertices)
        vertices.append({
            "idx": v_idx,
            "geom": pt,
            "z_m": z_hint,
        })
        return v_idx

    raw_edges = []
    for seg in split_records:
        coords = list(seg["geom"].coords)
        u_idx = get_or_create_vertex(Point(coords[0]), seg["z_start"])
        v_idx = get_or_create_vertex(Point(coords[-1]), seg["z_end"])
        if u_idx == v_idx:
            continue
        # Snap endpoints strictly to canonical vertex coordinates
        coords[0] = (vertices[u_idx]["geom"].x, vertices[u_idx]["geom"].y)
        coords[-1] = (vertices[v_idx]["geom"].x, vertices[v_idx]["geom"].y)
        seg["geom"] = LineString(coords)
        seg["u_idx"] = u_idx
        seg["v_idx"] = v_idx
        raw_edges.append(seg)

    # Enrich vertices with _nodes.shp and 1-to-1 nearest vertex per reference ouvrage
    vertex_to_ouvrage = {}
    vertex_best_dist = {}
    for ouv in ouvrages:
        best_v_idx = None
        best_d = ouvrage_tol
        for v in vertices:
            d = v["geom"].distance(ouv["geom"])
            if d <= best_d:
                best_d = d
                best_v_idx = v["idx"]
        if best_v_idx is not None:
            if best_v_idx not in vertex_to_ouvrage or best_d < vertex_best_dist[best_v_idx]:
                vertex_to_ouvrage[best_v_idx] = ouv
                vertex_best_dist[best_v_idx] = best_d

    used_ids = set()
    junction_counter = 0
    matched_existing_nodes = 0
    created_junctions = 0

    for v in vertices:
        pt = v["geom"]
        # Match nearest input hydraulic node
        best_nd = None
        best_nd_dist = 0.5
        for nd in nodes_in:
            d = pt.distance(nd["geom"])
            if d <= best_nd_dist:
                best_nd_dist = d
                best_nd = nd

        best_ouv = vertex_to_ouvrage.get(v["idx"])

        if best_nd is not None:
            matched_existing_nodes += 1
            raw_id = str(best_nd["id"]).strip() if best_nd["id"] else f"N_{v['idx']+1}"
            uid = raw_id
            suffix = 2
            while uid in used_ids:
                uid = f"{raw_id}_{suffix}"
                suffix += 1
            used_ids.add(uid)
            v["id_noeud"] = uid
            v["est_jonction_creee"] = 0
            v["z_m"] = best_nd["alt"] if best_nd["alt"] is not None else v["z_m"]
            v["demande"] = best_nd["demande"] if best_nd["demande"] is not None else 0.0
            v["type_noeud"] = best_ouv["type"] if best_ouv else "NoeudHydraulique"
            v["ouvrage_ref"] = best_ouv["id"] if best_ouv else None
        else:
            created_junctions += 1
            junction_counter += 1
            uid = f"NJ_{junction_counter:04d}"
            while uid in used_ids:
                junction_counter += 1
                uid = f"NJ_{junction_counter:04d}"
            used_ids.add(uid)
            v["id_noeud"] = uid
            v["est_jonction_creee"] = 1
            if best_ouv and v["z_m"] is None and best_ouv["alt"] is not None:
                v["z_m"] = best_ouv["alt"]
            v["demande"] = 0.0
            v["type_noeud"] = best_ouv["type"] if best_ouv else "NoeudJonction"
            v["ouvrage_ref"] = best_ouv["id"] if best_ouv else None

    # Fill any missing vertex elevations directly from the 30m COP30 DEM
    missing_v_indices = [i for i, v in enumerate(vertices) if v["z_m"] is None]
    dem_filled_count = 0
    if missing_v_indices:
        pts_xy = [(vertices[i]["geom"].x, vertices[i]["geom"].y) for i in missing_v_indices]
        sampled = sample_dem_elevations_29702(pts_xy)
        for v_i, z_val in zip(missing_v_indices, sampled):
            if z_val is not None:
                vertices[v_i]["z_m"] = z_val
                dem_filled_count += 1
    print(f"Sampled {dem_filled_count}/{len(missing_v_indices)} missing vertex altitudes from COP30 30m DEM.")

    # Step 3: Orient every edge noeud_amont -> noeud_aval
    hierarchy_rank = {
        "StationTraitement": 1,
        "Reservoir": 2,
        "NoeudHydraulique": 3,
        "NoeudJonction": 3,
        "PointDistribution": 4,
    }

    edges_final = []
    deg_in = defaultdict(int)
    deg_out = defaultdict(int)
    orientation_stats = defaultdict(int)

    for edge_num, seg in enumerate(raw_edges, start=1):
        u = vertices[seg["u_idx"]]
        v = vertices[seg["v_idx"]]
        zu = u["z_m"] if u["z_m"] is not None else seg["z_start"]
        zv = v["z_m"] if v["z_m"] is not None else seg["z_end"]

        ru = hierarchy_rank.get(u["type_noeud"], 3)
        rv = hierarchy_rank.get(v["type_noeud"], 3)

        reverse = False
        method = "trace_origine"
        if ru != rv and (ru in (1, 2, 4) or rv in (1, 2, 4)):
            if ru > rv:
                reverse = True
            method = "hierarchie_ouvrage"
        elif zu is not None and zv is not None and abs(zu - zv) >= 0.001:
            if zu < zv:
                reverse = True
            method = "gravitaire_z"
        elif zu is not None and zv is not None:
            method = "plat"

        orientation_stats[method] += 1

        if reverse:
            u, v = v, u
            zu, zv = zv, zu
            geom_oriented = LineString(list(reversed(seg["geom"].coords)))
        else:
            geom_oriented = seg["geom"]

        deg_out[u["id_noeud"]] += 1
        deg_in[v["id_noeud"]] += 1

        p = seg["props"]
        pente = round(zu - zv, 3) if (zu is not None and zv is not None) else None

        edges_final.append({
            "id_conduite": f"C_{edge_num:04d}",
            "id_origine": seg["parent_num"],
            "ordre_seg": seg["ordre_seg"],
            "noeud_amont": u["id_noeud"],
            "noeud_aval": v["id_noeud"],
            "longueur_m": round(geom_oriented.length, 3),
            "z_amont": round(zu, 3) if zu is not None else None,
            "z_aval": round(zv, 3) if zv is not None else None,
            "pente_m": pente,
            "sens_orientation": method,
            "role_conduite": "distribution",
            "id_metier": p.get("ID"),
            "nom_conduit": p.get("nomConduit"),
            "secteur": int(p["Secteur"]) if p.get("Secteur") is not None else None,
            "dn": int(p["DN_"]) if p.get("DN_") is not None else None,
            "materiau": p.get("Materiel"),
            "rugosite": int(p["Rugosite"]) if p.get("Rugosite") is not None else None,
            "station": p.get("STATION"),
            "reservoir": p.get("RESERVOIR"),
            "geom": geom_oriented,
        })

    for v in vertices:
        nid = v["id_noeud"]
        v["degre_entrant"] = deg_in[nid]
        v["degre_sortant"] = deg_out[nid]
        v["degre"] = deg_in[nid] + deg_out[nid]
        v["x_29702"] = round(v["geom"].x, 4)
        v["y_29702"] = round(v["geom"].y, 4)

    # Graph connectivity comparison (before vs after decomposition)
    # Before decomposition: cluster original 528 pipe endpoints only (without interior splits)
    orig_verts = []
    def get_orig_v(pt):
        for idx_ov, ov in enumerate(orig_verts):
            if pt.distance(ov) <= vertex_tol:
                return idx_ov
        orig_verts.append(pt)
        return len(orig_verts) - 1

    orig_edges_idx = []
    for p in pipes:
        cs = list(p["geom"].coords)
        u0 = get_orig_v(Point(cs[0]))
        v0 = get_orig_v(Point(cs[-1]))
        orig_edges_idx.append((u0, v0))
    orig_comps = connected_components_from_edges(orig_edges_idx, range(len(orig_verts)))

    decomp_edges_idx = [(e["noeud_amont"], e["noeud_aval"]) for e in edges_final]
    decomp_comps = connected_components_from_edges(decomp_edges_idx, [v["id_noeud"] for v in vertices])

    # Export GPKG (full attribute names), GeoJSON (EPSG:29702), and Shapefile (10-char DBF names)
    out_dir.mkdir(parents=True, exist_ok=True)

    edge_schema_full = {
        "geometry": "LineString",
        "properties": {
            "id_conduite": "str:20",
            "id_origine": "int",
            "ordre_seg": "int",
            "noeud_amont": "str:40",
            "noeud_aval": "str:40",
            "longueur_m": "float",
            "z_amont": "float",
            "z_aval": "float",
            "pente_m": "float",
            "sens_orientation": "str:30",
            "role_conduite": "str:20",
            "id_metier": "str:50",
            "nom_conduit": "str:30",
            "secteur": "int",
            "dn": "int",
            "materiau": "str:20",
            "rugosite": "int",
            "station": "str:80",
            "reservoir": "str:80",
        },
    }
    node_schema_full = {
        "geometry": "Point",
        "properties": {
            "id_noeud": "str:40",
            "type_noeud": "str:30",
            "est_jonction_creee": "int",
            "degre": "int",
            "degre_entrant": "int",
            "degre_sortant": "int",
            "z_m": "float",
            "demande": "float",
            "ouvrage_ref": "str:80",
            "x_29702": "float",
            "y_29702": "float",
        },
    }

    def edge_props_full(e):
        return {k: e[k] for k in edge_schema_full["properties"]}

    def node_props_full(v):
        return {
            "id_noeud": v["id_noeud"],
            "type_noeud": v["type_noeud"],
            "est_jonction_creee": v["est_jonction_creee"],
            "degre": v["degre"],
            "degre_entrant": v["degre_entrant"],
            "degre_sortant": v["degre_sortant"],
            "z_m": round(v["z_m"], 3) if v["z_m"] is not None else None,
            "demande": v["demande"],
            "ouvrage_ref": v["ouvrage_ref"],
            "x_29702": v["x_29702"],
            "y_29702": v["y_29702"],
        }

    # Save GeoPackage (full attributes)
    gpkg_edges = out_dir / "Conduites_DECOMPOSEES.gpkg"
    gpkg_nodes = out_dir / "Noeuds_DECOMPOSES.gpkg"
    with fiona.open(str(gpkg_edges), "w", driver="GPKG", crs=pipes_crs, schema=edge_schema_full) as dst:
        for e in edges_final:
            dst.write({"geometry": mapping(e["geom"]), "properties": edge_props_full(e)})
    with fiona.open(str(gpkg_nodes), "w", driver="GPKG", crs=pipes_crs, schema=node_schema_full) as dst:
        for v in vertices:
            dst.write({"geometry": mapping(v["geom"]), "properties": node_props_full(v)})

    # Save Shapefiles (QGIS / backend compatible <=10-char DBF field names)
    edge_schema_shp = {
        "geometry": "LineString",
        "properties": {
            "id_cond": "str:20",
            "id_orig": "int",
            "ordre_seg": "int",
            "n_amont": "str:40",
            "n_aval": "str:40",
            "long_m": "float:12.3",
            "z_amont": "float:12.3",
            "z_aval": "float:12.3",
            "pente_m": "float:12.3",
            "sens_ori": "str:30",
            "role_cond": "str:20",
            "id_metier": "str:50",
            "nom_cond": "str:30",
            "secteur": "int",
            "dn": "int",
            "materiau": "str:20",
            "rugosite": "int",
            "station": "str:80",
            "reservoir": "str:80",
        },
    }
    node_schema_shp = {
        "geometry": "Point",
        "properties": {
            "id_noeud": "str:40",
            "type_noeud": "str:30",
            "est_jonc": "int",
            "degre": "int",
            "deg_in": "int",
            "deg_out": "int",
            "z_m": "float:12.3",
            "demande": "float:12.3",
            "ouv_ref": "str:80",
            "x_29702": "float:14.4",
            "y_29702": "float:14.4",
        },
    }

    shp_edges = out_dir / "Conduites_DECOMPOSEES.shp"
    shp_nodes = out_dir / "Noeuds_DECOMPOSES.shp"
    with fiona.open(str(shp_edges), "w", driver="ESRI Shapefile", crs=pipes_crs, schema=edge_schema_shp, encoding="utf-8") as dst:
        for e in edges_final:
            dst.write({
                "geometry": mapping(e["geom"]),
                "properties": {
                    "id_cond": e["id_conduite"],
                    "id_orig": e["id_origine"],
                    "ordre_seg": e["ordre_seg"],
                    "n_amont": e["noeud_amont"],
                    "n_aval": e["noeud_aval"],
                    "long_m": e["longueur_m"],
                    "z_amont": e["z_amont"],
                    "z_aval": e["z_aval"],
                    "pente_m": e["pente_m"],
                    "sens_ori": e["sens_orientation"],
                    "role_cond": e["role_conduite"],
                    "id_metier": e["id_metier"],
                    "nom_cond": e["nom_conduit"],
                    "secteur": e["secteur"],
                    "dn": e["dn"],
                    "materiau": e["materiau"],
                    "rugosite": e["rugosite"],
                    "station": e["station"],
                    "reservoir": e["reservoir"],
                },
            })
    with fiona.open(str(shp_nodes), "w", driver="ESRI Shapefile", crs=pipes_crs, schema=node_schema_shp, encoding="utf-8") as dst:
        for v in vertices:
            dst.write({
                "geometry": mapping(v["geom"]),
                "properties": {
                    "id_noeud": v["id_noeud"],
                    "type_noeud": v["type_noeud"],
                    "est_jonc": v["est_jonction_creee"],
                    "degre": v["degre"],
                    "deg_in": v["degre_entrant"],
                    "deg_out": v["degre_sortant"],
                    "z_m": round(v["z_m"], 3) if v["z_m"] is not None else None,
                    "demande": v["demande"],
                    "ouv_ref": v["ouvrage_ref"],
                    "x_29702": v["x_29702"],
                    "y_29702": v["y_29702"],
                },
            })

    type_counts = defaultdict(int)
    for v in vertices:
        type_counts[v["type_noeud"]] += 1

    largest_orig = max((len(c) for c in orig_comps), default=0)
    largest_decomp = max((len(c) for c in decomp_comps), default=0)

    report = {
        "total_shapefile_records": len(pipes) + len(degenerate_valves),
        "degenerate_valve_records_excluded": len(degenerate_valves),
        "parent_conduites_in": len(pipes),
        "input_nodes_in": len(nodes_in),
        "decomposed_conduites_out": len(edges_final),
        "decomposed_nodes_out": len(vertices),
        "matched_existing_nodes": matched_existing_nodes,
        "created_junction_nodes": created_junctions,
        "interior_pipe_intersections_detected": total_pipe_intersections,
        "interior_node_splits_detected": total_interior_node_splits,
        "node_types": dict(type_counts),
        "orientation_methods": dict(orientation_stats),
        "dem_altitudes_filled": dem_filled_count,
        "edges_missing_z_amont": sum(1 for e in edges_final if e["z_amont"] is None),
        "edges_missing_z_aval": sum(1 for e in edges_final if e["z_aval"] is None),
        "nodes_missing_z": sum(1 for v in vertices if v["z_m"] is None),
        "self_loops": sum(1 for e in edges_final if e["noeud_amont"] == e["noeud_aval"]),
        "total_length_m": round(sum(e["longueur_m"] for e in edges_final), 2),
        "components_before_decomposition": len(orig_comps),
        "largest_component_before_nodes": largest_orig,
        "largest_component_before_pct": round((largest_orig / len(orig_verts)) * 100, 2) if orig_verts else 0.0,
        "components_after_decomposition": len(decomp_comps),
        "largest_component_after_nodes": largest_decomp,
        "largest_component_after_pct": round((largest_decomp / len(vertices)) * 100, 2) if vertices else 0.0,
    }
    report_path = out_dir / "decomposition_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== DECOMPOSITION REPORT ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    decompose_network()
