"""Export the ontology's ASSERTED facts (no reasoning) to a plain JSON data file.

This gives the rule-based baseline exactly the same educational content as
PyTutor, so the comparison isolates the representation and reasoning, not the
content. Run: python baseline/export_baseline.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pytutor.knowledge import OntologyKB  # noqa: E402

OUT = Path(__file__).with_name("content.json")


def export(path: Path = OUT):
    kb = OntologyKB(reason=False)
    o = kb.onto
    data = {"concepts": [], "misconceptions": [], "activities": [], "items": [], "patterns": []}
    for name in kb.concepts():
        c = o[name]
        data["concepts"].append({
            "id": name, "label": c.label.first(), "order": c.conceptOrder,
            "category": "BooleanLogicConcept" if o.BooleanLogicConcept in c.is_a else "ControlFlowConcept",
            "direct_prerequisites": sorted(p.name for p in c.hasDirectPrerequisite)})
    for name in kb.misconceptions():
        m = kb.misconception(name)
        data["misconceptions"].append({k: m[k] for k in (
            "id", "code", "label", "concept", "description", "incorrect_reasoning",
            "correct_explanation", "feedback", "sources")})
    for a in o.RemedialActivity.instances():
        data["activities"].append({
            "id": a.name, "label": a.label.first(), "type": a.is_a[0].name,
            "addresses": [m.name for m in a.addressesMisconception],
            "requires": sorted(c.name for c in a.activityRequiresConcept),
            "instructions": a.activityInstructions})
    for q in kb.items():
        data["items"].append(kb.item(q))
    for p in o.ResponsePattern.instances():
        data["patterns"].append({"id": p.name, "item": p.patternForItem.name, "answer": p.answerValue,
                                 "misconceptions": sorted(m.name for m in p.evidencesMisconception)})
    data["activities"].sort(key=lambda a: a["id"])
    data["patterns"].sort(key=lambda p: p["id"])
    path.write_text(json.dumps(data, indent=2))
    return data


if __name__ == "__main__":
    d = export()
    print("Wrote", OUT, {k: len(v) for k, v in d.items()})
