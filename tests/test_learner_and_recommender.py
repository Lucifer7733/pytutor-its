"""BKT arithmetic, evidence rule, recommendation oracle and baseline equivalence."""
import random
import pytest
from pytutor.learner_model import BKTParams, bkt_update, MisconceptionEvidence, LearnerModel
from pytutor.recommender import recommend, readiness
from pytutor.tutor import Tutor


def test_bkt_hand_computed():
    prm = BKTParams()
    # correct: 0.3*0.9 / (0.27 + 0.7*0.1) = 0.794118 ; + (1-0.794118)*0.2 = 0.835294
    assert bkt_update(0.3, True, 0.1, prm) == pytest.approx(0.835294, abs=1e-6)
    # incorrect: 0.3*0.1 / (0.03 + 0.7*0.9) = 0.045455 ; + 0.954545*0.2 = 0.236364
    assert bkt_update(0.3, False, 0.1, prm) == pytest.approx(0.236364, abs=1e-6)


def test_two_correct_free_answers_reach_mastery():
    p = bkt_update(bkt_update(0.3, True, 0.1, BKTParams()), True, 0.1, BKTParams())
    assert p >= 0.95


@pytest.mark.parametrize("events,status", [
    ([], "none"),
    ([("Q11", "support")], "possible"),
    ([("Q11", "support"), ("Q12", "support")], "probable"),
    ([("Q11", "support"), ("Q11", "support")], "possible"),       # same item twice is not new evidence
    ([("Q11", "support"), ("Q12", "contra")], "not supported"),
    ([("Q11", "support"), ("Q12", "contra"), ("Q13", "support")], "possible"),
])
def test_evidence_rule(events, status):
    ev = MisconceptionEvidence()
    for i, k in events:
        ev.add(i, k)
    assert ev.status == status


def _session(kb, mastered=(), evidence=(), remediated=None, attempted=()):
    lm = LearnerModel(kb.concepts())
    for c in mastered:
        lm.mastery[c] = 0.99
    for m, i, k in evidence:
        lm.record(m, i, k)
    return lm, {"attempted": list(attempted), "remediated": remediated or {}}


ALL_BUT_ORDER = ["comparison_operators", "boolean_expressions", "logical_operators",
                 "if_statement", "if_else", "if_elif_else"]

# Oracle: expected decisions written from the rule specification, before running the code.
ORACLE = [
    ("fresh learner", dict(), ("practise", "comparison_operators", "Q01")),
    ("first two concepts mastered", dict(mastered=["comparison_operators", "boolean_expressions"]),
     ("practise", "logical_operators", "Q06")),
    ("M2 possible -> confirm with a separating item",
     dict(evidence=[("M2_elif_as_independent_if", "Q11", "support")], attempted=["Q11"]),
     ("confirm", "M2_elif_as_independent_if", "Q12")),
    ("M2 probable -> remediate",
     dict(evidence=[("M2_elif_as_independent_if", "Q11", "support"), ("M2_elif_as_independent_if", "Q12", "support")],
          attempted=["Q11", "Q12"]),
     ("remediate", "M2_elif_as_independent_if", "A2_elif_trace")),
    ("M2 remediated, not re-tested -> check",
     dict(evidence=[("M2_elif_as_independent_if", "Q11", "support"), ("M2_elif_as_independent_if", "Q12", "support")],
          attempted=["Q11", "Q12"], remediated={"M2_elif_as_independent_if": 2}),
     ("check_remediation", "M2_elif_as_independent_if", "Q13")),
    ("M2 persists after remediation -> weakest implicated prerequisite",
     dict(evidence=[("M2_elif_as_independent_if", q, "support") for q in ("Q11", "Q12", "Q13")],
          attempted=["Q11", "Q12", "Q13"], remediated={"M2_elif_as_independent_if": 2},
          mastered=["comparison_operators", "boolean_expressions", "if_statement"]),
     ("review_prerequisite", "M2_elif_as_independent_if", "if_else")),
    ("everything mastered", dict(mastered=ALL_BUT_ORDER + ["condition_ordering"]), ("complete", None, None)),
]


@pytest.mark.parametrize("name,state,expected", ORACLE, ids=[o[0] for o in ORACLE])
@pytest.mark.parametrize("which", ["kb", "bkb"])
def test_recommendation_oracle(request, which, name, state, expected):
    k = request.getfixturevalue(which)
    lm, sess = _session(k, **state)
    rec = recommend(k, lm, sess)
    action, a1, a2 = expected
    assert rec["action"] == action
    if action == "practise":
        assert (rec["concept"], rec["item"]) == (a1, a2)
    elif action == "remediate":
        assert (rec["misconception"], rec["activity"]["id"]) == (a1, a2)
    elif action in ("confirm", "check_remediation"):
        assert (rec["misconception"], rec["item"]) == (a1, a2)
    elif action == "review_prerequisite":
        assert (rec["misconception"], rec["concept"]) == (a1, a2)


def test_readiness_uses_inferred_prerequisites(kb, kb_noreason):
    """Learner chooses 'Order of conditions' having mastered only its DIRECT prerequisites."""
    for k, expect_ready in ((kb, False), (kb_noreason, True)):
        lm, _ = _session(k, mastered=["if_elif_else", "logical_operators"])
        assert readiness(k, lm, "condition_ordering")["ready"] is expect_ready


def test_baseline_equivalent_on_random_sessions(kb, bkb):
    from sim.learners import run_session
    for seed in range(25):
        traces = []
        for k in (kb, bkb):
            rng = random.Random(seed)
            held = {m for m in k.misconceptions() if rng.random() < 0.4}
            trace, _ = run_session(k, held, rng, max_steps=40)
            traces.append(trace)
        assert traces[0] == traces[1], seed
