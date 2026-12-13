"""Outer loop: choose what the learner does next.

Priority order (each rule returns a decision plus the facts it relied on):
  1. A misconception that is still 'probable' after its remediation was given
     -> review the weakest prerequisite it IMPLICATES (inferred property chain).
  2. A 'probable' misconception not yet remediated -> its remedial activity.
  3. A 'possible' misconception -> a confirmatory item that also diagnoses it
     (evidence-seeking selection), preferring items that separate it from rivals.
  4. Otherwise the first unmastered concept whose FULL prerequisite set
     (transitive closure, inferred) is mastered -> an item for that concept.
"""
from __future__ import annotations


def _unattempted(items, attempted):
    return [i for i in items if i not in attempted]


def recommend(kb, learner, session) -> dict:
    attempted = session["attempted"]
    remediated = session["remediated"]
    statuses = {m: learner.status(m) for m in kb.misconceptions()}

    # Rule 1: persistent misconception after remediation -> implicated prerequisites
    for m, st in statuses.items():
        if st == "probable" and m in remediated and remediated[m] < len(learner.evidence[m].events):
            weak = [c for c in kb.concepts()
                    if c in kb.implicated_prerequisites(m) and not learner.is_mastered(c)]
            if weak:
                target = min(weak, key=lambda c: learner.mastery[c])
                items = _unattempted(kb.items_for_concept(target), attempted) or kb.items_for_concept(target)
                return {"action": "review_prerequisite", "misconception": m, "concept": target,
                        "item": items[0], "rule": 1,
                        "facts": [("implicatesPrerequisite", m, target, "inferred")]}

    # Rule 2: probable and not yet remediated -> remedial activity
    for m, st in statuses.items():
        if st == "probable" and m not in remediated:
            acts = kb.remediation_for(m)
            if acts:
                return {"action": "remediate", "misconception": m, "activity": acts[0], "rule": 2,
                        "facts": [("misconceptionAddressedBy", m, acts[0]["id"], "asserted")]}

    # Rule 2b: remediated but not yet re-tested -> post-remediation check item
    for m, st in statuses.items():
        if st == "probable" and m in remediated and remediated[m] == len(learner.evidence[m].events):
            probes = _unattempted(kb.diagnostic_items_for(m), attempted)
            if probes:
                return {"action": "check_remediation", "misconception": m, "item": probes[0], "rule": 2,
                        "facts": [("misconceptionDiagnosedBy", m, probes[0], "asserted")]}

    # Rule 3: possible -> confirmatory probe
    possible = [m for m, st in statuses.items() if st == "possible"]
    for m in possible:
        rivals = set(possible) - {m}
        probes = _unattempted(kb.diagnostic_items_for(m), attempted)
        if probes:
            def separates(q):  # prefer items whose patterns do not also evidence a rival
                return 0 if all(q not in kb.diagnostic_items_for(r) for r in rivals) else 1
            probes.sort(key=lambda q: (separates(q), q))
            return {"action": "confirm", "misconception": m, "item": probes[0], "rule": 3,
                    "facts": [("misconceptionDiagnosedBy", m, probes[0], "asserted")]}

    # Rule 4: next concept whose full prerequisite set is mastered
    for c in kb.concepts():
        if learner.is_mastered(c):
            continue
        prereqs = kb.prerequisites(c)
        if all(learner.is_mastered(p) for p in prereqs):
            items = _unattempted(kb.items_for_concept(c), attempted)
            if not items:   # bank exhausted: re-use the least recently attempted item
                order = {q: i for i, q in enumerate(attempted)}
                items = sorted(kb.items_for_concept(c), key=lambda q: order.get(q, -1))
            facts = [("requiresConcept", c, p, prov) for p, prov in sorted(prereqs.items())]
            return {"action": "practise", "concept": c, "item": items[0], "rule": 4, "facts": facts}

    return {"action": "complete", "rule": 4, "facts": []}


def readiness(kb, learner, concept: str) -> dict:
    """Learner-chosen navigation: may the learner start `concept` now?

    Uses the FULL prerequisite set. With the reasoner this includes indirect
    prerequisites inferred from the transitive requiresConcept property;
    without it, only the directly asserted prerequisites would be checked.
    """
    prereqs = kb.prerequisites(concept)
    missing = sorted((p for p in prereqs if not learner.is_mastered(p)),
                     key=lambda p: kb.concepts().index(p))
    return {"concept": concept, "ready": not missing, "missing": missing,
            "facts": [("requiresConcept", concept, p, prov) for p, prov in sorted(prereqs.items())]}
