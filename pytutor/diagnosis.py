"""Inner loop, step 1: classify a response and collect misconception evidence."""
from __future__ import annotations
from .knowledge import normalise


def diagnose(kb, item_id: str, answer: str) -> dict:
    item = kb.item(item_id)
    if item["type"] == "multiple_choice":
        correct = answer.strip().lower() == item["correct"].strip().lower()
    else:
        correct = normalise(answer) == normalise(item["correct"])
    hits = [] if correct else kb.misconceptions_for_response(item_id, answer)
    candidates = sorted({h["misconception"] for h in hits})
    if correct:
        outcome = "correct"
    elif candidates:
        outcome = "ambiguous" if len(candidates) > 1 else "misconception"
    else:
        outcome = "unknown_error"   # wrong, but no known misconception explains it
    # Misconceptions this item can diagnose: a correct answer is counter-evidence.
    diagnosable = sorted(m for m in kb.misconceptions() if item_id in kb.diagnostic_items_for(m))
    return {"item": item, "answer": answer, "correct": correct, "outcome": outcome,
            "candidates": candidates, "patterns": hits, "diagnosable": diagnosable}
