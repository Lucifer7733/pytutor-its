"""Simulated learners. All outputs of this module are SIMULATED, not human data.

A simulated learner holds a ground-truth set of misconceptions. On an item a
held misconception applies to, it gives that misconception's predicted
answer with probability `consistency`; otherwise it answers correctly, except
for random slips with probability `slip`.
"""
from __future__ import annotations
import random
import re
from pytutor.knowledge import normalise
from pytutor.recommender import recommend
from pytutor.tutor import Tutor
from .interpreters import predict


def slip_variants(code: str, correct: str) -> list[str]:
    """Plausible wrong answers that are NOT produced by any modelled misconception."""
    toks = correct.split()
    out = set()
    if toks and len(toks[0]) > 2:
        out.add(" ".join([toks[0][:-1]] + toks[1:]))            # typo: dropped character
    if len(toks) > 1:
        out.add(" ".join(reversed(toks)))                         # order swapped
    out.add(correct + " " + correct)                              # duplicated output
    for lit in re.findall(r"print\('([^']*)'\)", code):           # output of another branch
        if normalise(lit) != normalise(correct):
            out.add(lit)
    if correct in ("True", "False"):
        out.add("False" if correct == "True" else "True")
    return sorted(v for v in out if normalise(v) != normalise(correct))


def simulate_answer(kb, item_id: str, held: set, rng: random.Random,
                    slip: float = 0.10, consistency: float = 0.80):
    it = kb.item(item_id)
    if it["type"] == "multiple_choice":
        applicable = {m: [p for p in _mc_options(kb, item_id, m)] for m in sorted(held)}
        applicable = {m: o for m, o in applicable.items() if o}
        if applicable and rng.random() < consistency:
            m = rng.choice(sorted(applicable))
            return rng.choice(applicable[m]), "misconception", m
        if rng.random() < slip:
            wrong = [o["key"] for o in it["options"] if o["key"] != it["correct"]]
            return rng.choice(wrong), "slip", None
        return it["correct"], "correct", None
    preds = {m: predict(m, it["code"]) for m in sorted(held)}
    applicable = sorted(m for m, p in preds.items() if p is not None and normalise(p) != normalise(it["correct"]))
    if applicable and rng.random() < consistency:
        m = rng.choice(applicable)
        return preds[m], "misconception", m
    if rng.random() < slip:
        return rng.choice(slip_variants(it["code"], it["correct"])), "slip", None
    return it["correct"], "correct", None


def _mc_options(kb, item_id, m):
    # For multiple-choice items the misconception's options are, by construction,
    # the authored distractors (a known circularity, reported as such).
    return sorted({r_ans for r_ans in ("a", "b", "c", "d")
                   if m in {h["misconception"] for h in kb.misconceptions_for_response(item_id, r_ans)}})


def run_session(kb, held: set, rng: random.Random, max_steps: int = 60,
                slip: float = 0.10, consistency: float = 0.80, start: str = "Q01"):
    """Adaptive tutoring session with a simulated learner; remediation is assumed
    to be completed but NOT to change the learner (no learning effect is modelled
    for misconceptions, a deliberately pessimistic assumption)."""
    t = Tutor(kb)
    s = t.new_session()
    q, trace = start, []
    for _ in range(max_steps):
        ans, kind, m = simulate_answer(kb, q, held, rng, slip, consistency)
        r = t.step(s, q, ans)
        rec = r["recommendation"]
        row = {"item": q, "answer": ans, "kind": kind, "true_m": m, "outcome": r["outcome"],
               "candidates": tuple(r["candidates"]), "action": rec["action"]}
        while rec["action"] == "remediate":
            row.setdefault("remediated", []).append(rec["misconception"])
            t.complete_activity(s, rec["misconception"])
            rec = recommend(kb, s["learner"], s)
        row["next"] = rec["action"]
        trace.append(row)
        if rec["action"] == "complete":
            break
        q = rec["item"]
    return trace, s
