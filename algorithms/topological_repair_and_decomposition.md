# Formal Algorithms for Topological Repair and Graph Decomposition

This document provides the formal specification for reproducing the conversion of disconnected utility GIS polylines into a directed graph $G = (V, E)$ prior to RDF triplification in **RAEP-KG**.

---

## Algorithm 1: GEOS Spatial Snapping and Topological Graph Decomposition

**Inputs:**
- Raw conduit polylines $\mathcal{L} = \{\ell_1, \dots, \ell_N\}$ in projected CRS (`EPSG:29702`), excluding `27` zero-length `*_valve*` artifacts ($N = 501$ active polylines).
- Facility point sets: treatment plants $\mathcal{S}$ (`3`), storage reservoirs $\mathcal{R}$ (`6`), JIRAMA standpipes $\mathcal{P}$ (`24`), and surveyed hydraulic vertices $\mathcal{H}$.
- Spatial tolerance threshold $\varepsilon$ (base sensitivity benchmark at $\varepsilon = 1.0\text{ m}$; production layer `V5_GLOBAL` snapping bounded at $4.96\text{ m}$ with $85.1\%$ within $\le 1.0\text{ m}$).
- Copernicus 30 m Digital Elevation Model raster $D_{\text{COP30}}$.

**Outputs:**
- Decomposed vertex set $V$ (`611` graph vertices: `424` `raep:HydraulicNode`, `178` `raep:JunctionNode`, `6` `raep:Reservoir`, and `3` `raep:WaterTreatmentPlant`).
- Decomposed directed edge set $E$ (`702` `raep:Conduit` edges) with complete endpoints (`raep:upstreamNode`, `raep:downstreamNode`), elevation attributes (`raep:zStart`, `raep:zEnd`, `raep:elevationDrop`), and `OGC:CRS84` (`EPSG:4326`) geometries.

```text
Procedure BuildDecomposedNetworkGraph(L, S, R, P, H, eps, D_COP30):
  1. // Phase A: Spatial snapping at tolerance eps
     K_endpoints <- extractAllLineEndpoints(L)
     clusters    <- connectedComponents(K_endpoints, dist <= eps)
     For each polyline l in L:
       snap l.start and l.end to cluster centroids in clusters
       snap endpoints within eps of any point in (S U R U P U H) to that facility

  2. // Phase B: Planar intersection detection & vertex splitting
     V_interior <- empty set
     For each pair (l_i, l_j) in L x L with i < j:
       If l_i intersects l_j at an interior point x (not an endpoint of both):
         V_interior <- V_interior U {x}        // marked as JunctionNode
     For each facility or endpoint vertex v in (S U R U P U H):
       If v lies within eps of the interior of a polyline l in L:
         project v orthogonally onto l and add split point to V_interior

     E_raw <- empty list
     For each l in L:
       split_pts <- sortAlongLine(l, (V_interior intersect buffer(l, eps)))
       segments  <- splitPolylineAtPoints(l, split_pts)
       For idx, seg in enumerate(segments):
         if length(seg) > 0:
           u <- registerOrReuseVertex(seg.start, V)
           v <- registerOrReuseVertex(seg.end,   V)
           if u != v:
             append (seg, u, v, parent_id=l.id, order=idx+1) to E_raw

  3. // Phase C: DEM elevation completion & directed edge orientation
     For each vertex v in V:
       If v.z is NULL:
         v.z <- bilinearSample(D_COP30, v.coords)

     E <- empty list
     For each (seg, u, v, parent_id, order) in E_raw:
       z_u <- u.z ; z_v <- v.z
       If |z_u - z_v| > 0.05:                    // Gravity rule (gravity_z)
         If z_u > z_v: (upstream, downstream, rule) <- (u, v, "gravity_z")
         Else:         (upstream, downstream, rule) <- (v, u, "gravity_z"); reverse(seg)
       Else if facilityRank(u) < facilityRank(v): // Hierarchy rule (facility_hierarchy)
         (upstream, downstream, rule) <- (u, v, "facility_hierarchy")
       Else if facilityRank(v) < facilityRank(u):
         (upstream, downstream, rule) <- (v, u, "facility_hierarchy"); reverse(seg)
       Else:
         (upstream, downstream, rule) <- (u, v, "flat")

       reproject(seg, EPSG:29702 -> OGC:CRS84)
       append edge(upstream, downstream, seg, z_u, z_v, rule, parent_id, order) to E

  4. For each v in V:
       reproject(v.coords, EPSG:29702 -> OGC:CRS84)
       compute connectivityDegree(v), inDegree(v), outDegree(v) over (V, E)

  Return G = (V, E)
```

---

## Verified Execution Summary on Haute Matsiatra Dataset
- **Input active polylines**: `501` (`27` zero-length valve records excluded)
- **Decomposed directed edges (`raep:Conduit`)**: `702` (`152,125.14 m`, `0` self-loops)
- **Orientation breakdown**: `568` `gravity_z`, `72` `facility_hierarchy`, `62` `flat`
- **Decomposed graph vertices**: `611` (`424` `raep:HydraulicNode`, `178` `raep:JunctionNode`, `6` `raep:Reservoir`, `3` `raep:WaterTreatmentPlant`; `93` vertices completed from `D_COP30`)
- **Connectedness**: `13` connected components; giant component = `582 / 611` vertices (**95.25%**) and `685 / 702` edges (`149,868.89 m`).
