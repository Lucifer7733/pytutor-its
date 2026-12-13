"""Ontology: consistency, inference, competency questions and fault injection."""
import shutil
import pytest
from owlready2 import World, sync_reasoner, OwlReadyInconsistentOntologyError
from pytutor.competency import evaluate, CQS, run_cq
from pytutor.knowledge import OntologyKB, DEFAULT_OWL, load_owl


def test_released_ontology_is_consistent(kb):
    assert kb.reasoned and kb.consistent


def test_transitive_prerequisites_are_inferred(kb, kb_noreason):
    assert set(kb_noreason.prerequisites("condition_ordering")) == {"if_elif_else", "logical_operators"}
    full = kb.prerequisites("condition_ordering")
    assert set(full) == {"if_elif_else", "logical_operators", "if_else", "if_statement",
                         "boolean_expressions", "comparison_operators"}
    assert full["if_else"] == "inferred" and full["if_elif_else"] == "asserted"


def test_property_chain_inference(kb, kb_noreason):
    assert kb_noreason.implicated_prerequisites("M2_elif_as_independent_if") == set()
    assert kb.implicated_prerequisites("M2_elif_as_independent_if") == {
        "if_else", "if_statement", "boolean_expressions", "comparison_operators"}


def test_defined_class_classification(kb, kb_noreason):
    assert kb.misconception_category("M1_and_or_confusion") == ("BooleanLogicMisconception", "inferred")
    assert kb.misconception_category("M4_branch_order_irrelevant") == ("ControlFlowMisconception", "inferred")
    assert kb_noreason.misconception_category("M1_and_or_confusion") == (None, "none")


@pytest.mark.parametrize("cq", CQS, ids=[c["id"] for c in CQS])
def test_competency_question(kb, cq):
    assert run_cq(kb, cq) == cq["expected"]


def test_reasoner_dependence_of_cqs(kb_noreason):
    failing = {r["id"] for r in evaluate(kb_noreason) if not r["pass"]}
    assert failing == {c["id"] for c in CQS if c["needs_reasoner"]}


# ---------------------------------------------------------------- fault injection
def _load_copy(tmp_path):
    p = tmp_path / "faulty.owl"
    shutil.copy(DEFAULT_OWL, p)
    w = World()
    return w, load_owl(w, p)


def test_fault_disjointness_violation_detected(tmp_path):
    w, o = _load_copy(tmp_path)
    o.M1_and_or_confusion.is_a.append(o.ProgrammingConcept)   # a misconception cannot be a concept
    with pytest.raises(OwlReadyInconsistentOntologyError):
        with o:
            sync_reasoner(w, debug=0)


def test_fault_two_correct_answers_detected(tmp_path):
    w, o = _load_copy(tmp_path)
    # correctAnswer is functional: two different literals are contradictory
    value, datatype = o.world._to_rdf("True")
    o._add_data_triple_spod(o.Q01.storid, o.correctAnswer.storid, value, datatype)
    with pytest.raises(OwlReadyInconsistentOntologyError):
        with o:
            sync_reasoner(w, debug=0)


def test_fault_pattern_linked_to_two_items_detected(tmp_path):
    # OWL has no unique-name assumption, so the reasoner first tries to merge Q11 and Q12.
    w, o = _load_copy(tmp_path)
    o._add_obj_triple_spo(o.RP_Q11_08.storid, o.patternForItem.storid, o.Q12.storid)
    with pytest.raises(OwlReadyInconsistentOntologyError):
        with o:
            sync_reasoner(w, debug=0)


def test_fault_missing_remediation_not_detected_by_reasoner_but_by_cq(tmp_path):
    """Open-world assumption: a missing link is not a contradiction."""
    w, o = _load_copy(tmp_path)
    o.A2_elif_trace.addressesMisconception = []
    with o:
        sync_reasoner(w, debug=0)              # no exception: still consistent
    p = tmp_path / "faulty2.owl"
    o.save(file=str(p))
    k = OntologyKB(p)
    cq10 = next(c for c in CQS if c["id"] == "CQ10")
    assert run_cq(k, cq10) == {"M2_elif_as_independent_if"}


def test_cq12_is_not_vacuous(tmp_path):
    w, o = _load_copy(tmp_path)
    for p in list(o.M1_and_or_confusion.misconceptionDiagnosedBy):
        if p.patternForItem.name != "Q06":
            p.evidencesMisconception = []
    p = tmp_path / "faulty3.owl"
    o.save(file=str(p))
    k = OntologyKB(p, reason=False)
    cq12 = next(c for c in CQS if c["id"] == "CQ12")
    assert run_cq(k, cq12) == {"M1_and_or_confusion"}


def test_without_alldifferent_fault_still_caught_by_functional_data(tmp_path):
    """Control: even without AllDifferent, merging Q11 and Q12 would give one item two
    different values of the functional property correctAnswer, so HermiT still objects.
    AllDifferent is therefore a second, independent guard, not the only one."""
    import importlib.util, sys
    spec = importlib.util.spec_from_file_location("build_ontology", DEFAULT_OWL.parent / "build_ontology.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    p = tmp_path / "no_distinct.owl"
    mod.build(p, distinct=False, world=World())
    w = World(); o = load_owl(w, p)
    o._add_obj_triple_spo(o.RP_Q11_08.storid, o.patternForItem.storid, o.Q12.storid)
    with pytest.raises(OwlReadyInconsistentOntologyError):
        with o:
            sync_reasoner(w, debug=0)
