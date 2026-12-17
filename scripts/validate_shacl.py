"""
SHACL formal validation suite for RAEP-KG (Physical Network & Territory).
Validates the complete graph (data/raep_kg_rhm.ttl) and runs anomaly-rejection tests.
"""

import json
import time
from pathlib import Path

import pyshacl
import rdflib


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
DATA_GRAPH_PATH = REPO_ROOT / "data" / "raep_kg_rhm.ttl"
SHAPES_GRAPH_PATH = REPO_ROOT / "shapes" / "raep_shapes.ttl"
OUT_REPORT_JSON = REPO_ROOT / "evaluation" / "shacl_validation_report.json"


def main():
    print("=" * 70)
    print(" RAEP-KG — SHACL VALIDATION SUITE")
    print("=" * 70)

    t0 = time.perf_counter()
    g_data = rdflib.Graph()
    g_data.parse(str(DATA_GRAPH_PATH), format="turtle")
    parse_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    conforms, results_graph, results_text = pyshacl.validate(
        data_graph=g_data,
        shacl_graph=str(SHAPES_GRAPH_PATH),
        shacl_graph_format="turtle",
        sparql=True,
    )
    shacl_sec = time.perf_counter() - t1

    SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    violations = sum(1 for _ in results_graph.triples((None, SH.resultSeverity, SH.Violation)))
    warnings = sum(1 for _ in results_graph.triples((None, SH.resultSeverity, SH.Warning)))

    print(f"[Nominal] Parse: {parse_sec:.2f}s | SHACL: {shacl_sec:.2f}s | Conforms={conforms} | Violations={violations} | Warnings={warnings}")

    # Test 2a: Hierarchy violation (DistributionPoint -> supplies -> Reservoir)
    raep = rdflib.Namespace("http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/")
    g_anom_hier = rdflib.Graph()
    for t in g_data:
        g_anom_hier.add(t)
    g_anom_hier.add((raep.DistributionPoint_10, raep.supplies, raep.Reservoir_1))
    conforms_hier, res_hier, _ = pyshacl.validate(data_graph=g_anom_hier, shacl_graph=str(SHAPES_GRAPH_PATH), sparql=True)
    v_hier = sum(1 for _ in res_hier.triples((None, SH.resultSeverity, SH.Violation)))
    print(f"[Anomaly 1 - Hierarchy inversion] Conforms={conforms_hier} | Violations={v_hier}")

    # Test 2b: Topological self-loop (Conduit_0001 downstreamNode == upstreamNode)
    g_anom_loop = rdflib.Graph()
    for t in g_data:
        g_anom_loop.add(t)
    c1 = raep.Conduit_0001
    amont = next(g_anom_loop.objects(c1, raep.upstreamNode))
    g_anom_loop.add((c1, raep.downstreamNode, amont))
    conforms_loop, res_loop, _ = pyshacl.validate(data_graph=g_anom_loop, shacl_graph=str(SHAPES_GRAPH_PATH), sparql=True)
    v_loop = sum(1 for _ in res_loop.triples((None, SH.resultSeverity, SH.Violation)))
    print(f"[Anomaly 2 - Self-loop conduit] Conforms={conforms_loop} | Violations={v_loop}")

    report = {
        "data_graph": DATA_GRAPH_PATH.name,
        "data_triples": len(g_data),
        "parse_time_sec": round(parse_sec, 3),
        "shacl_time_sec": round(shacl_sec, 3),
        "nominal_conforms": conforms,
        "nominal_violations": violations,
        "nominal_warnings": warnings,
        "nominal_summary_text": results_text.strip(),
        "test_hierarchy_inversion_blocked": not conforms_hier,
        "test_hierarchy_inversion_violations": v_hier,
        "test_self_loop_blocked": not conforms_loop,
        "test_self_loop_violations": v_loop,
    }
    OUT_REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=" * 70)


if __name__ == "__main__":
    main()
