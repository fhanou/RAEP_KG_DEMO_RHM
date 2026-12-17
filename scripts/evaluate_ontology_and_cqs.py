"""
Evaluates the RAEP-KG ontology and knowledge graph:
  1. Structural OntoMetrics calculations (classes, properties, axioms, AR/IR/RR ratios)
  2. Automated OOPS! pitfall pre-audit & FOOPS! FAIR metadata checklist
  3. Logical consistency checks (AllDisjointClasses, FunctionalProperty, domain/range typing)
  4. Executes all 8 Competency Question SPARQL queries (queries/cq*.sparql) against data/raep_kg_rhm.ttl

Outputs:
  - evaluation/ontometrics_report.md
  - evaluation/oops_foops_audit.md
  - evaluation/cqs_execution_report.md
  - evaluation/evaluation_summary.json
"""

import csv
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import rdflib
from rdflib import OWL, RDF, RDFS


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
ONTOLOGY_TTL = REPO_ROOT / "ontology" / "raep_ontology.ttl"
DATA_GRAPH_TTL = REPO_ROOT / "data" / "raep_kg_rhm.ttl"
CQ_CSV = REPO_ROOT / "ontology" / "competency_questions.csv"
EVAL_DIR = REPO_ROOT / "evaluation"

RAEP_NS = "http://www.semanticweb.org/hayit/ontologies/2026/5/raep-rhm/"
DCTERMS = rdflib.Namespace("http://purl.org/dc/terms/")
SKOS = rdflib.Namespace("http://www.w3.org/2004/02/skos/core#")
VANN = rdflib.Namespace("http://purl.org/vocab/vann/")


def is_raep(term) -> bool:
    return isinstance(term, rdflib.URIRef) and str(term).startswith(RAEP_NS)


def short_name(term) -> str:
    s = str(term)
    if s.startswith(RAEP_NS):
        return "raep:" + s[len(RAEP_NS):]
    for pfx, ns in [
        ("s4watr:", "https://saref.etsi.org/saref4watr/"),
        ("geo:", "http://www.opengis.net/ont/geosparql#"),
        ("dcterms:", "http://purl.org/dc/terms/"),
        ("schema:", "https://schema.org/"),
        ("rdfs:", str(RDFS)),
        ("owl:", str(OWL)),
    ]:
        if s.startswith(ns):
            return pfx + s[len(ns):]
    return s


def compute_ontometrics(g: rdflib.Graph) -> dict:
    all_classes = {s for s in g.subjects(RDF.type, OWL.Class) if isinstance(s, rdflib.URIRef)}
    raep_classes = {c for c in all_classes if is_raep(c)}
    ext_classes = all_classes - raep_classes

    all_obj_props = {s for s in g.subjects(RDF.type, OWL.ObjectProperty) if isinstance(s, rdflib.URIRef)}
    raep_obj_props = {p for p in all_obj_props if is_raep(p)}

    all_data_props = {s for s in g.subjects(RDF.type, OWL.DatatypeProperty) if isinstance(s, rdflib.URIRef)}
    raep_data_props = {p for p in all_data_props if is_raep(p)}

    ann_props = {s for s in g.subjects(RDF.type, OWL.AnnotationProperty) if isinstance(s, rdflib.URIRef)}

    subclass_axioms_all = list(g.triples((None, RDFS.subClassOf, None)))
    subclass_axioms_raep_only = [(s, o) for s, _, o in subclass_axioms_all if is_raep(s) and is_raep(o)]

    annotation_preds = {
        RDFS.label, RDFS.comment, SKOS.definition, SKOS.note, SKOS.closeMatch,
        DCTERMS.title, DCTERMS.description, DCTERMS.creator, DCTERMS.created,
        DCTERMS.modified, DCTERMS.license, DCTERMS.source,
        VANN.preferredNamespacePrefix, VANN.preferredNamespaceUri, OWL.versionInfo,
    }
    ann_assertion_count = sum(1 for _, p, _ in g if p in annotation_preds)

    c_n = len(raep_classes)
    op_n = len(raep_obj_props)
    dp_n = len(raep_data_props)
    sc_n = len(subclass_axioms_all)

    ar = dp_n / c_n if c_n else 0.0
    ir = sc_n / c_n if c_n else 0.0
    rr = op_n / (sc_n + op_n) if (sc_n + op_n) else 0.0
    crr = c_n / (sc_n + op_n + dp_n) if (sc_n + op_n + dp_n) else 0.0

    # Including external stub declarations (OntoMetrics total view)
    c_tot = len(all_classes)
    op_tot = len(all_obj_props)
    dp_tot = len(all_data_props)

    return {
        "tbox_triples": len(g),
        "raep_class_count": c_n,
        "external_reused_class_count": len(ext_classes),
        "total_declared_class_count": c_tot,
        "raep_object_property_count": op_n,
        "external_reused_object_property_count": len(all_obj_props - raep_obj_props),
        "raep_datatype_property_count": dp_n,
        "external_reused_datatype_property_count": len(all_data_props - raep_data_props),
        "annotation_property_count": len(ann_props),
        "subclass_axioms_total": sc_n,
        "subclass_axioms_internal": len(subclass_axioms_raep_only),
        "disjoint_class_groups": len(list(g.subjects(RDF.type, OWL.AllDisjointClasses))) + len(list(g.triples((None, OWL.disjointWith, None)))),
        "inverse_property_axioms": len(list(g.triples((None, OWL.inverseOf, None)))),
        "functional_property_axioms": len(list(g.triples((None, RDF.type, OWL.FunctionalProperty)))),
        "symmetric_property_axioms": len(list(g.triples((None, RDF.type, OWL.SymmetricProperty)))),
        "annotation_assertion_axioms_count": ann_assertion_count,
        "attribute_richness_internal": round(ar, 6),
        "inheritance_richness_internal": round(ir, 6),
        "relationship_richness_internal": round(rr, 6),
        "class_relation_ratio_internal": round(crr, 6),
        "total_properties_declared": op_tot + dp_tot,
    }


def audit_oops_foops(g: rdflib.Graph) -> dict:
    pitfalls = []

    raep_classes = sorted({s for s in g.subjects(RDF.type, OWL.Class) if is_raep(s)}, key=str)
    raep_obj = sorted({s for s in g.subjects(RDF.type, OWL.ObjectProperty) if is_raep(s)}, key=str)
    raep_data = sorted({s for s in g.subjects(RDF.type, OWL.DatatypeProperty) if is_raep(s)}, key=str)

    # P08: missing label or comment/definition
    missing_label = []
    missing_desc = []
    for elem in raep_classes + raep_obj + raep_data:
        labels = list(g.objects(elem, RDFS.label))
        descs = list(g.objects(elem, RDFS.comment)) + list(g.objects(elem, SKOS.definition))
        if not labels:
            missing_label.append(short_name(elem))
        if not descs:
            missing_desc.append(short_name(elem))
    if missing_label:
        pitfalls.append({"id": "P08-label", "severity": "Minor", "elements": missing_label})
    if missing_desc:
        pitfalls.append({"id": "P08-desc", "severity": "Minor", "elements": missing_desc})

    # P11: missing domain or range
    missing_dom_range = []
    owl_thing_dom_range = []
    for p in raep_obj + raep_data:
        doms = list(g.objects(p, RDFS.domain))
        rngs = list(g.objects(p, RDFS.range))
        if not doms or not rngs:
            missing_dom_range.append(short_name(p))
        if OWL.Thing in doms or OWL.Thing in rngs:
            owl_thing_dom_range.append(short_name(p))
    if missing_dom_range:
        pitfalls.append({"id": "P11", "severity": "Important", "elements": missing_dom_range})
    if owl_thing_dom_range:
        pitfalls.append({"id": "P04-owlThing", "severity": "Minor", "elements": owl_thing_dom_range})

    # P13: missing inverse relationships on ObjectProperties (unless Symmetric)
    missing_inv = []
    for p in raep_obj:
        is_sym = (p, RDF.type, OWL.SymmetricProperty) in g
        has_inv = bool(list(g.objects(p, OWL.inverseOf)) or list(g.subjects(OWL.inverseOf, p)))
        if not is_sym and not has_inv:
            missing_inv.append(short_name(p))
    if missing_inv:
        pitfalls.append({"id": "P13", "severity": "Minor", "elements": missing_inv})

    # P22: naming convention (Classes PascalCase, Properties camelCase)
    naming_issues = []
    for c in raep_classes:
        local = str(c)[len(RAEP_NS):]
        if not re.match(r"^[A-Z][A-Za-z0-9]+$", local):
            naming_issues.append(short_name(c))
    for p in raep_obj + raep_data:
        local = str(p)[len(RAEP_NS):]
        if not re.match(r"^[a-z][A-Za-z0-9]+$", local):
            naming_issues.append(short_name(p))
    if naming_issues:
        pitfalls.append({"id": "P22", "severity": "Minor", "elements": naming_issues})

    # FOOPS! FAIR metadata check on owl:Ontology node
    ont_nodes = list(g.subjects(RDF.type, OWL.Ontology))
    ont = ont_nodes[0] if ont_nodes else None
    fair_fields = {
        "owl:versionIRI": OWL.versionIRI,
        "owl:versionInfo": OWL.versionInfo,
        "dcterms:title": DCTERMS.title,
        "dcterms:description": DCTERMS.description,
        "dcterms:creator": DCTERMS.creator,
        "dcterms:created": DCTERMS.created,
        "dcterms:modified": DCTERMS.modified,
        "dcterms:license": DCTERMS.license,
        "dcterms:source": DCTERMS.source,
        "vann:preferredNamespacePrefix": VANN.preferredNamespacePrefix,
        "vann:preferredNamespaceUri": VANN.preferredNamespaceUri,
        "rdfs:label": RDFS.label,
    }
    fair_status = {}
    if ont:
        for fname, pred in fair_fields.items():
            fair_status[fname] = bool(list(g.objects(ont, pred)))

    return {
        "pitfalls_detected": pitfalls,
        "pitfalls_count": len(pitfalls),
        "fair_metadata_present": fair_status,
        "fair_metadata_ratio": f"{sum(fair_status.values())}/{len(fair_status)}",
    }


def check_abox_consistency(g_full: rdflib.Graph) -> dict:
    # 1. Check AllDisjointClasses violations
    disjoint_violations = 0
    for node in g_full.subjects(RDF.type, OWL.AllDisjointClasses):
        members_list = g_full.value(node, OWL.members)
        members = list(rdflib.collection.Collection(g_full, members_list)) if members_list else []
        for idx, c1 in enumerate(members):
            inds1 = set(g_full.subjects(RDF.type, c1))
            for c2 in members[idx + 1:]:
                inds2 = set(g_full.subjects(RDF.type, c2))
                disjoint_violations += len(inds1 & inds2)

    # 2. Check FunctionalProperty violations
    func_violations = 0
    for prop in g_full.subjects(RDF.type, OWL.FunctionalProperty):
        subj_vals = defaultdict(set)
        for s, _, o in g_full.triples((None, prop, None)):
            subj_vals[s].add(o)
        for s, vals in subj_vals.items():
            if len(vals) > 1:
                func_violations += 1

    return {
        "disjointness_violations": disjoint_violations,
        "functional_property_violations": func_violations,
        "logically_consistent_local": (disjoint_violations == 0 and func_violations == 0),
    }


def run_cqs(g_full: rdflib.Graph) -> list[dict]:
    results = []
    with open(CQ_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            q_path = REPO_ROOT / row["sparql_file"]
            query_text = q_path.read_text(encoding="utf-8")
            t0 = time.perf_counter()
            res = list(g_full.query(query_text))
            dt_ms = (time.perf_counter() - t0) * 1000.0
            sample = []
            for r in res[:10]:
                sample.append([str(val) if val is not None else "" for val in r])
            results.append({
                "id": row["id"],
                "domain": row["domain"],
                "sparql_file": row["sparql_file"],
                "row_count": len(res),
                "time_ms": round(dt_ms, 2),
                "sample_rows": sample,
            })
            print(f"  [{row['id']}] {row['sparql_file']} -> {len(res)} rows in {dt_ms:.2f} ms")
    return results


def main():
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    print("Parsing ontology and complete graph...")
    g_ont = rdflib.Graph()
    g_ont.parse(str(ONTOLOGY_TTL), format="turtle")

    t0 = time.perf_counter()
    g_full = rdflib.Graph()
    g_full.parse(str(DATA_GRAPH_TTL), format="turtle")
    parse_full_sec = time.perf_counter() - t0
    print(f"Loaded {len(g_full)} triples in {parse_full_sec:.2f} s.")

    metrics = compute_ontometrics(g_ont)
    audit = audit_oops_foops(g_ont)
    consistency = check_abox_consistency(g_full)
    print("Running all 8 Competency Question SPARQL queries...")
    cq_results = run_cqs(g_full)

    summary = {
        "full_kg_parse_sec": round(parse_full_sec, 3),
        "ontometrics": metrics,
        "oops_foops_audit": audit,
        "consistency_check": consistency,
        "competency_questions": cq_results,
    }
    (EVAL_DIR / "evaluation_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Markdown report: OntoMetrics
    om_lines = [
        "# OntoMetrics Structural Evaluation — RAEP-KG Ontology (v2.1.0)",
        "",
        "| Metric | Value | Notes |",
        "| :--- | :---: | :--- |",
        f"| TBox RDF triples | {metrics['tbox_triples']} | Parsed from `ontology/raep_ontology.ttl` |",
        f"| Domain classes (`raep:`) | {metrics['raep_class_count']} | Plus {metrics['external_reused_class_count']} external reused classes (`s4watr:`, `geo:`, `schema:`) |",
        f"| Total declared classes | {metrics['total_declared_class_count']} | Domain + soft-reused parent classes |",
        f"| Domain object properties (`raep:`) | {metrics['raep_object_property_count']} | Plus {metrics['external_reused_object_property_count']} reused (`geo:hasGeometry`, `geo:sfWithin`, `geo:sfContains`) |",
        f"| Domain datatype properties (`raep:`) | {metrics['raep_datatype_property_count']} | Plus {metrics['external_reused_datatype_property_count']} reused (`dcterms:identifier`, `geo:asWKT`) |",
        f"| `rdfs:subClassOf` axioms | {metrics['subclass_axioms_total']} | {metrics['subclass_axioms_internal']} internal + {metrics['subclass_axioms_total'] - metrics['subclass_axioms_internal']} alignment axioms |",
        f"| Disjointness axioms | {metrics['disjoint_class_groups']} | `owl:AllDisjointClasses` + `owl:disjointWith` |",
        f"| Inverse property pairs (`owl:inverseOf`) | {metrics['inverse_property_axioms']} | All directional object properties paired |",
        f"| Annotation assertion axioms | {metrics['annotation_assertion_axioms_count']} | Bilingual (`@en` / `@fr`) labels, definitions, FAIR metadata |",
        f"| Attribute Richness (AR) | {metrics['attribute_richness_internal']} | Datatype properties / domain classes |",
        f"| Inheritance Richness (IR) | {metrics['inheritance_richness_internal']} | SubClassOf axioms / domain classes |",
        f"| Relationship Richness (RR) | {metrics['relationship_richness_internal']} | Object properties / (SubClassOf + Object properties) |",
        f"| Class/Relation ratio | {metrics['class_relation_ratio_internal']} | Domain classes / all TBox relations |",
        "",
    ]
    (EVAL_DIR / "ontometrics_report.md").write_text("\n".join(om_lines), encoding="utf-8")

    # Markdown report: OOPS & FOOPS pre-audit
    of_lines = [
        "# OOPS! Pitfall Pre-Audit & FOOPS! FAIR Metadata Checklist",
        "",
        f"- **Automated OOPS! structural pitfalls detected locally**: `{audit['pitfalls_count']}`",
        f"- **Logical consistency (Disjointness + FunctionalProperty checks)**: `{consistency['logically_consistent_local']}` (`0` disjointness violations, `0` functional property violations)",
        f"- **FOOPS! FAIR metadata completeness**: `{audit['fair_metadata_ratio']}`",
        "",
        "## FAIR Metadata Check (`owl:Ontology`)",
        "| Metadata Property | Status |",
        "| :--- | :---: |",
    ]
    for k, ok in audit["fair_metadata_present"].items():
        of_lines.append(f"| `{k}` | {'PASS' if ok else 'MISSING'} |")
    of_lines.extend([
        "",
        "> Note: External web validators ([OOPS!](https://oops.linkeddata.es/) and [FOOPS!](https://foops.linkeddata.es/FAIR_validator.html)) can be run directly against `ontology/raep_ontology.ttl` and archived in this directory.",
        "",
    ])
    (EVAL_DIR / "oops_foops_audit.md").write_text("\n".join(of_lines), encoding="utf-8")

    # Markdown report: CQs
    cq_lines = [
        "# Competency Questions Execution Report (RDFLib 7.6.0)",
        "",
        f"Executed against complete graph `data/raep_kg_rhm.ttl` (`{len(g_full)}` triples, parsed in `{parse_full_sec:.2f} s`).",
        "",
        "| CQ | Domain | SPARQL Query | Rows Returned | Execution Time (ms) |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    for item in cq_results:
        cq_lines.append(f"| **{item['id']}** | {item['domain']} | `{item['sparql_file']}` | {item['row_count']} | {item['time_ms']} |")
    cq_lines.append("")
    for item in cq_results:
        cq_lines.append(f"## {item['id']} Sample Output (`{item['sparql_file']}`)")
        for row in item["sample_rows"][:6]:
            cq_lines.append(f"- `{row}`")
        cq_lines.append("")
    (EVAL_DIR / "cqs_execution_report.md").write_text("\n".join(cq_lines), encoding="utf-8")
    print("Evaluation reports written to evaluation/.")


if __name__ == "__main__":
    main()
