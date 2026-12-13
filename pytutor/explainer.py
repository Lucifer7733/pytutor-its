"""Build a learner-facing explanation from the facts each decision actually used.

Each step carries a provenance tag: 'asserted' (stored in the ontology),
'inferred' (derived by the HermiT reasoner), 'computed' (derived by baseline
code) or 'observed' (learner evidence held in the Python learner model).
"""
from __future__ import annotations

SUPPORT_TOOL = {   # chosen from the misconception's (inferred) category
    "BooleanLogicMisconception": "a truth table",
    "ControlFlowMisconception": "an execution trace",
}


def explain(kb, diag: dict, learner, rec: dict) -> list[dict]:
    steps = []
    item = diag["item"]
    if diag["correct"]:
        steps.append({"text": f"Your answer to {item['id']} matches the correct output.", "prov": "observed"})
    for h in diag["patterns"]:
        m = kb.misconception(h["misconception"])
        steps.append({"text": f"Your answer to {item['id']} matches response pattern {h['pattern']}, "
                              f"which is evidence for {m['code']} ({m['label']}).", "prov": "asserted"})
        cat, prov = kb.misconception_category(h["misconception"])
        if cat:
            steps.append({"text": f"{m['code']} is classified as a {cat} because it concerns "
                                  f"'{kb.concept_label(m['concept'])}', so {SUPPORT_TOOL[cat]} is shown.",
                          "prov": prov})
        ev = learner.evidence.get(h["misconception"])
        n = ev.run_length if ev else 0
        steps.append({"text": f"Evidence so far: {n} item(s) in a row point to {m['code']}; status is "
                              f"'{learner.status(h['misconception'])}'. One answer alone is never treated as proof.",
                      "prov": "observed"})
    if diag["outcome"] == "unknown_error":
        steps.append({"text": "Your answer is not correct, but it does not match any known misconception, "
                              "so no misconception is assigned.", "prov": "observed"})

    a = rec["action"]
    if a == "practise":
        pre = sorted(rec["facts"], key=lambda f: f[3])
        asserted = [kb.concept_label(f[2]) for f in pre if f[3] == "asserted"]
        derived = [kb.concept_label(f[2]) for f in pre if f[3] != "asserted"]
        txt = f"Next: practise '{kb.concept_label(rec['concept'])}'"
        if asserted or derived:
            txt += ". Its prerequisites are all mastered"
            if asserted:
                txt += f" (directly required: {', '.join(asserted)}"
                txt += f"; also required through those: {', '.join(derived)})" if derived else ")"
        steps.append({"text": txt + ".", "prov": "inferred" if any(f[3] == "inferred" for f in pre)
                      else ("computed" if derived else "asserted")})
    elif a == "confirm":
        steps.append({"text": f"Next item {rec['item']} also diagnoses {kb.misconception(rec['misconception'])['code']}; "
                              "a second matching answer would raise confidence, a correct one would lower it.",
                      "prov": "asserted"})
    elif a == "check_remediation":
        steps.append({"text": f"You completed the activity for {kb.misconception(rec['misconception'])['code']}; "
                              f"item {rec['item']} checks whether it helped.", "prov": "asserted"})
    elif a == "remediate":
        steps.append({"text": f"Two separate items now point to {kb.misconception(rec['misconception'])['code']}, "
                              f"so the activity '{rec['activity']['label']}', which addresses it, is recommended.",
                      "prov": "asserted"})
    elif a == "review_prerequisite":
        m = kb.misconception(rec["misconception"])
        steps.append({"text": f"{m['code']} persisted after its activity. A misconception about "
                              f"'{kb.concept_label(m['concept'])}' implicates its prerequisites; the weakest is "
                              f"'{kb.concept_label(rec['concept'])}', so review that first.",
                      "prov": rec["facts"][0][3]})
    elif a == "complete":
        steps.append({"text": "Every concept is mastered.", "prov": "observed"})
    return steps
