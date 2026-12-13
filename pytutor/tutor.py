"""Tutoring engine: one inner-loop cycle per learner response.

Works with any knowledge base exposing the same interface, so the
ontology-based KB and the JSON baseline KB run through identical code.
"""
from __future__ import annotations
from .learner_model import LearnerModel, BKTParams
from .diagnosis import diagnose
from .recommender import recommend
from .explainer import explain, SUPPORT_TOOL

PLACEMENT = ["Q01", "Q05", "Q06", "Q09", "Q10", "Q11", "Q13"]  # one item per concept


class Tutor:
    def __init__(self, kb, params: BKTParams | None = None):
        self.kb = kb
        self.params = params or BKTParams()

    def new_session(self) -> dict:
        return {"learner": LearnerModel(self.kb.concepts(), self.params),
                "attempted": [], "remediated": {}, "history": []}

    def step(self, session: dict, item_id: str, answer: str) -> dict:
        kb, learner = self.kb, session["learner"]
        if len(answer) > 500:
            raise ValueError("Answer too long")
        diag = diagnose(kb, item_id, answer)

        # Update mastery for every concept the item assesses (BKT).
        for c in diag["item"]["concepts"]:
            learner.update_concept(c, diag["correct"], diag["item"]["type"])

        # Update misconception evidence: support from matching patterns,
        # contradiction from a correct answer to an item that could have shown it.
        for m in diag["candidates"]:
            learner.record(m, item_id, "support")
        if diag["correct"]:
            for m in diag["diagnosable"]:
                learner.record(m, item_id, "contra")

        session["attempted"].append(item_id)
        rec = recommend(kb, learner, session)
        steps = explain(kb, diag, learner, rec)

        feedback = []
        for m in diag["candidates"]:
            info = kb.misconception(m)
            cat, _ = kb.misconception_category(m)
            feedback.append({"code": info["code"], "label": info["label"], "status": learner.status(m),
                             "feedback": info["feedback"], "explanation": info["correct_explanation"],
                             "support_tool": SUPPORT_TOOL.get(cat)})
        result = {"item": item_id, "answer": answer, "correct": diag["correct"],
                  "outcome": diag["outcome"], "candidates": diag["candidates"],
                  "feedback": feedback, "recommendation": rec, "explanation": steps,
                  "state": learner.snapshot()}
        session["history"].append(result)
        return result

    def complete_activity(self, session: dict, misconception: str):
        """Mark remediation delivered; remember how much evidence existed at that moment."""
        ev = session["learner"].evidence.get(misconception)
        session["remediated"][misconception] = len(ev.events) if ev else 0
