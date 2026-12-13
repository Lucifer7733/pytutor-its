"""Competency questions (CQs): requirements the ontology must answer.

Each CQ is a SPARQL query run against the (reasoned) ontology plus the answer
expected by the domain analysis. `needs_reasoner` records whether the CQ can
be answered from asserted triples alone.
"""
CQS = [
    {"id": "CQ1", "question": "Which concepts must a learner master before 'Order of conditions'?",
     "sparql": "SELECT ?p WHERE { { :condition_ordering :hasDirectPrerequisite ?p } UNION { :condition_ordering :requiresConcept ?p } }",
     "expected": {"if_elif_else", "logical_operators", "if_else", "if_statement", "boolean_expressions", "comparison_operators"},
     "needs_reasoner": True},
    {"id": "CQ2", "question": "Which concepts have no prerequisites (entry points)?",
     "sparql": "SELECT ?c WHERE { ?c a/rdfs:subClassOf* :ProgrammingConcept . FILTER NOT EXISTS { ?c :hasDirectPrerequisite ?p } }",
     "expected": {"comparison_operators"}, "needs_reasoner": False},
    {"id": "CQ3", "question": "Which misconceptions concern the concept 'if-elif-else'?",
     "sparql": "SELECT ?m WHERE { ?m :misconceptionRelatedToConcept :if_elif_else }",
     "expected": {"M2_elif_as_independent_if"}, "needs_reasoner": False},
    {"id": "CQ4", "question": "Which misconception does the answer 'Pass Merit' to item Q11 evidence?",
     "sparql": "SELECT ?m WHERE { ?r :patternForItem :Q11 ; :answerValue \"Pass Merit\" ; :evidencesMisconception ?m }",
     "expected": {"M2_elif_as_independent_if"}, "needs_reasoner": False},
    {"id": "CQ5", "question": "Which remedial activity addresses M2?",
     "sparql": "SELECT ?a WHERE { ?a :addressesMisconception :M2_elif_as_independent_if }",
     "expected": {"A2_elif_trace"}, "needs_reasoner": False},
    {"id": "CQ6", "question": "Which diagnostic items can provide evidence for M4?",
     "sparql": "SELECT DISTINCT ?q WHERE { ?r :evidencesMisconception :M4_branch_order_irrelevant ; :patternForItem ?q }",
     "expected": {"Q11", "Q13", "Q14"}, "needs_reasoner": False},
    {"id": "CQ7", "question": "Which misconceptions are about Boolean logic rather than control flow?",
     "sparql": "SELECT ?m WHERE { ?m a :BooleanLogicMisconception }",
     "expected": {"M1_and_or_confusion", "M3_assignment_as_comparison"}, "needs_reasoner": True},
    {"id": "CQ8", "question": "Which prerequisite concepts are implicated when M4 persists?",
     "sparql": "SELECT ?c WHERE { :M4_branch_order_irrelevant :implicatesPrerequisite ?c }",
     "expected": {"if_elif_else", "if_else", "if_statement", "boolean_expressions", "comparison_operators", "logical_operators"},
     "needs_reasoner": True},
    {"id": "CQ9", "question": "Which items assess comparison operators?",
     "sparql": "SELECT ?q WHERE { ?q :itemAssessesConcept :comparison_operators }",
     "expected": {"Q01", "Q02", "Q03", "Q04"}, "needs_reasoner": False},
    {"id": "CQ10", "question": "Is any misconception left without a remedial activity? (completeness)",
     "sparql": "SELECT ?m WHERE { ?m a/rdfs:subClassOf* :Misconception . FILTER NOT EXISTS { ?a :addressesMisconception ?m } }",
     "expected": set(), "needs_reasoner": False},
    {"id": "CQ11", "question": "Which response patterns are ambiguous (evidence for more than one misconception)?",
     "sparql": "SELECT ?r WHERE { ?r :evidencesMisconception ?m } GROUP BY ?r HAVING (COUNT(?m) > 1)",
     "expected": {"RP_Q14_13"}, "needs_reasoner": False},
    {"id": "CQ12", "question": "Which misconceptions have fewer than two diagnostic items (cannot reach 'probable')?",
     "sparql": "SELECT ?m WHERE { ?m a/rdfs:subClassOf* :Misconception . OPTIONAL { ?r :evidencesMisconception ?m ; :patternForItem ?q } } GROUP BY ?m HAVING (COUNT(DISTINCT ?q) < 2)",
     "expected": set(), "needs_reasoner": False},
]


def run_cq(kb, cq) -> set:
    rows = kb.sparql(cq["sparql"])
    return {r[0].name if hasattr(r[0], "name") else str(r[0]) for r in rows if r and r[0] is not None}


def evaluate(kb) -> list[dict]:
    out = []
    for cq in CQS:
        got = run_cq(kb, cq)
        out.append({"id": cq["id"], "question": cq["question"], "expected": sorted(cq["expected"]),
                    "got": sorted(got), "pass": got == cq["expected"], "needs_reasoner": cq["needs_reasoner"]})
    return out
