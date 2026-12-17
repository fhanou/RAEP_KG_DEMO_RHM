"""
Syncs the physical-network ontology, complete 110,105-triple KG,
SPARQL queries, and English ontology_index.json into RAEP_KG_Platform/backend/Ontologie.
"""

import datetime as dt
import json
import shutil
from pathlib import Path

import rdflib
from rdflib import OWL, RDF, RDFS

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
PLATFORM_ONT_DIR = REPO_ROOT / "backend" / "Ontologie"

ONT_SRC = REPO_ROOT / "ontology" / "raep_ontology.ttl"
KG_SRC = REPO_ROOT / "data" / "raep_kg_rhm.ttl"
QUERIES_DIR = REPO_ROOT / "queries"

RAEP = rdflib.Namespace("http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/")
DCTERMS = rdflib.Namespace("http://purl.org/dc/terms/")


def english_label(g: rdflib.Graph, res, fallback: str) -> str:
    for lbl in g.objects(res, RDFS.label):
        if isinstance(lbl, rdflib.Literal) and lbl.language == "en":
            return str(lbl)
    for lbl in g.objects(res, RDFS.label):
        return str(lbl)
    return fallback


def main():
    PLATFORM_ONT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Copy refactored ontology
    for target in ["ontologie_raep_rhm.ttl", "ontologie_raep_rhm_en.ttl"]:
        shutil.copy2(ONT_SRC, PLATFORM_ONT_DIR / target)

    # 2. Copy complete 110,105-triple knowledge graph (no observations, ~7.68 MB)
    for target in [
        "graphe_raep_rhm.ttl",
        "graphe_raep_rhm_protege_extrait.ttl",
        "graphe_raep_rhm_protege_extrait_en.ttl",
    ]:
        shutil.copy2(KG_SRC, PLATFORM_ONT_DIR / target)

    # 3. Concatenate English CQ SPARQL queries for requetes_demo_raep.sparql
    sparql_blocks = []
    for qf in sorted(QUERIES_DIR.glob("cq*.sparql")):
        sparql_blocks.append(qf.read_text(encoding="utf-8").strip())
    combined_sparql = "\n\n".join(sparql_blocks) + "\n"
    for target in ["requetes_demo_raep.sparql", "requetes_demo_raep_en.sparql"]:
        (PLATFORM_ONT_DIR / target).write_text(combined_sparql, encoding="utf-8")

    # 4. Build English ontology_index.json from the exact loaded graph
    g = rdflib.Graph()
    g.parse(str(KG_SRC), format="turtle")

    class_specs = [
        ("Region", "Region", "AdministrativeDivisions"),
        ("Municipality", "Municipality", "AdministrativeDivisions"),
        ("Neighborhood", "Neighborhood (Fokontany)", "AdministrativeDivisions"),
        ("WaterIntake", "Water Intake", "HydraulicInfrastructure"),
        ("WaterTreatmentPlant", "Water Treatment Plant", "HydraulicInfrastructure"),
        ("Reservoir", "Storage Tank / Reservoir", "HydraulicInfrastructure"),
        ("DistributionPoint", "Distribution Point", "HydraulicInfrastructure"),
        ("HydraulicNode", "Hydraulic Node", "HydraulicInfrastructure"),
        ("JunctionNode", "Topological Junction Node", "HydraulicInfrastructure"),
        ("Conduit", "Conduit", "HydraulicInfrastructure"),
    ]

    class_counts = []
    individuals_by_class = []
    sample_limit = 80

    for local_name, eng_label, group_name in class_specs:
        cls_uri = RAEP[local_name]
        subjects = sorted(set(g.subjects(RDF.type, cls_uri)), key=lambda u: str(u))
        class_counts.append({"classe": f"raep:{local_name}", "nombre": len(subjects)})

        samples = []
        for s in subjects[:sample_limit]:
            iri_str = str(s)
            short_id = "raep:" + iri_str.split("raep-rhm/")[-1]
            lbl = english_label(g, s, short_id)
            samples.append({"id": short_id, "label": lbl, "iri": iri_str})

        individuals_by_class.append({
            "class": f"raep:{local_name}",
            "label": eng_label,
            "group": group_name,
            "count": len(subjects),
            "individuals": samples,
        })

    index_payload = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "source": "RAEP-KG (Decomposed Graph + OGC CRS84 + SAREF4WATR, Network Only)",
        "crs": "OGC:CRS84 / EPSG:4326",
        "triple_count": len(g),
        "class_counts": class_counts,
        "individuals_by_class": individuals_by_class,
    }

    index_text = json.dumps(index_payload, ensure_ascii=False, indent=2)
    for target in ["ontology_index.json", "ontology_index_en.json"]:
        (PLATFORM_ONT_DIR / target).write_text(index_text, encoding="utf-8")

    print(f"Synced ontology bundle to {PLATFORM_ONT_DIR} ({len(g)} triples).")


if __name__ == "__main__":
    main()
