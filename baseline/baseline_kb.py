"""Rule-based baseline knowledge base: same interface as OntologyKB, no ontology.

Content comes from content.json (exported asserted facts). Everything the
ontology obtains from the reasoner is re-implemented here in plain Python; the
functions marked REIMPLEMENTS are the code an ontology would make unnecessary.
"""
from __future__ import annotations
import json
from pathlib import Path
from pytutor.knowledge import normalise

DEFAULT_JSON = Path(__file__).with_name("content.json")


class BaselineKB:
    kind = "baseline"

    def __init__(self, path: Path | str = DEFAULT_JSON):
        d = json.loads(Path(path).read_text())
        self.c = {x["id"]: x for x in d["concepts"]}
        self.m = {x["id"]: x for x in d["misconceptions"]}
        self.a = {x["id"]: x for x in d["activities"]}
        self.i = {x["id"]: x for x in d["items"]}
        self.p = d["patterns"]
        self.consistent = True
        self.reasoning_seconds = 0.0

    # --- concepts -----------------------------------------------------------
    def concepts(self):
        return [k for k, _ in sorted(self.c.items(), key=lambda kv: kv[1]["order"])]

    def concept_label(self, c):
        return self.c[c]["label"]

    def concept_category(self, c):
        return self.c[c]["category"]

    def direct_prerequisites(self, c):
        return set(self.c[c]["direct_prerequisites"])

    def prerequisites(self, c):
        # REIMPLEMENTS: transitivity of requiresConcept (graph traversal)
        direct = self.direct_prerequisites(c)
        out, stack = {}, list(direct)
        while stack:
            p = stack.pop()
            if p in out:
                continue
            out[p] = "asserted" if p in direct else "computed"
            stack.extend(self.c[p]["direct_prerequisites"])
        return out

    # --- misconceptions -----------------------------------------------------
    def misconceptions(self):
        return sorted(self.m)

    def misconception(self, m):
        return dict(self.m[m])

    def misconception_category(self, m):
        # REIMPLEMENTS: defined classes BooleanLogicMisconception / ControlFlowMisconception
        cat = self.c[self.m[m]["concept"]]["category"]
        return cat.replace("Concept", "Misconception"), "computed"

    def implicated_prerequisites(self, m):
        # REIMPLEMENTS: property chain misconceptionRelatedToConcept o requiresConcept
        return set(self.prerequisites(self.m[m]["concept"]))

    def remediation_for(self, m):
        # REIMPLEMENTS: inverse property misconceptionAddressedBy
        return [{k: a[k] for k in ("id", "label", "type", "instructions", "requires")}
                for a in sorted(self.a.values(), key=lambda a: a["id"]) if m in a["addresses"]]

    def diagnostic_items_for(self, m):
        # REIMPLEMENTS: inverse property misconceptionDiagnosedBy
        return sorted({p["item"] for p in self.p if m in p["misconceptions"]})

    # --- items --------------------------------------------------------------
    def items(self):
        return sorted(self.i)

    def item(self, q):
        return dict(self.i[q])

    def items_for_concept(self, c):
        return sorted(q for q, it in self.i.items() if c in it["concepts"])

    def misconceptions_for_response(self, q, answer):
        target = normalise(answer)
        return [{"misconception": m, "pattern": p["id"]} for p in self.p
                if p["item"] == q and normalise(p["answer"]) == target for m in p["misconceptions"]]
