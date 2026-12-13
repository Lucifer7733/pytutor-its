"""Items match real Python; diagnosis behaves as specified; models agree with the KB."""
import pytest
from pytutor.diagnosis import diagnose
from pytutor.knowledge import normalise
from sim.interpreters import run_actual, predict, MODELS


def test_every_stored_answer_matches_real_python(kb):
    for q in kb.items():
        it = kb.item(q)
        if it["type"] == "predict_output":
            assert normalise(run_actual(it["code"])) == normalise(it["correct"]), q


def test_q03_really_is_a_syntax_error(kb):
    assert run_actual(kb.item("Q03")["code"]) == "SyntaxError"
    assert kb.item("Q03")["correct"] == "b"


def test_normalise():
    assert normalise("Pass\nMerit") == normalise("'pass', 'merit'") == "pass merit"


@pytest.mark.parametrize("q,answer,outcome,cands", [
    ("Q11", "Pass", "correct", []),
    ("Q11", "Pass\nMerit", "misconception", ["M2_elif_as_independent_if"]),
    ("Q11", "Merit", "misconception", ["M4_branch_order_irrelevant"]),
    ("Q14", "A", "ambiguous", ["M2_elif_as_independent_if", "M4_branch_order_irrelevant"]),
    ("Q10", "even", "unknown_error", []),
    ("Q03", "d", "misconception", ["M3_assignment_as_comparison"]),
    ("Q04", "c", "unknown_error", []),
])
def test_diagnosis(kb, q, answer, outcome, cands):
    d = diagnose(kb, q, answer)
    assert d["outcome"] == outcome and d["candidates"] == cands


@pytest.mark.parametrize("m", sorted(MODELS))
def test_kb_patterns_agree_with_executable_models(kb, m):
    """Every output a misconception model predicts must be in the KB, and vice versa."""
    for q in kb.items():
        it = kb.item(q)
        if it["type"] != "predict_output":
            continue
        pred = predict(m, it["code"])
        model_says = pred is not None and normalise(pred) != normalise(it["correct"])
        if model_says:
            assert m in diagnose(kb, q, pred)["candidates"], (q, pred)
        kb_patterns = [p for p in kb.diagnostic_items_for(m) if p == q]
        if kb_patterns and not model_says:
            pytest.fail(f"KB has a pattern for {m} on {q} the model does not predict")
