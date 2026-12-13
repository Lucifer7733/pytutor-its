"""Learner model: Bayesian knowledge tracing per concept plus misconception evidence.

Kept outside the ontology on purpose: mastery changes on every response, and
OWL's open-world semantics cannot conclude that a learner has NOT mastered a
concept merely because no mastery assertion exists.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class BKTParams:
    p_init: float = 0.30      # P(L0): prior probability the concept is already known
    p_transit: float = 0.20   # P(T): probability of learning at each opportunity
    p_slip: float = 0.10      # P(S): known but answered wrongly
    p_guess_free: float = 0.10  # P(G) for predict-the-output items (free answer)
    p_guess_mc: float = 0.25    # P(G) for 4-option multiple-choice items
    mastery: float = 0.95     # threshold for "mastered"


def bkt_update(p: float, correct: bool, guess: float, prm: BKTParams) -> float:
    """One Bayesian knowledge tracing step (Corbett and Anderson's model)."""
    s = prm.p_slip
    if correct:
        post = p * (1 - s) / (p * (1 - s) + (1 - p) * guess)
    else:
        post = p * s / (p * s + (1 - p) * (1 - guess))
    return post + (1 - post) * prm.p_transit


@dataclass
class MisconceptionEvidence:
    """Chronological evidence for one misconception, one event per distinct item."""
    events: list[tuple[str, str]] = field(default_factory=list)  # (item, 'support'|'contra')

    def add(self, item: str, kind: str):
        if any(i == item for i, _ in self.events):
            return  # repeated answers to the same item are not new evidence
        self.events.append((item, kind))

    @property
    def support_items(self) -> list[str]:
        return [i for i, k in self.events if k == "support"]

    @property
    def run_length(self) -> int:
        """Supporting items since the most recent contradicting item."""
        n = 0
        for _, k in reversed(self.events):
            if k == "contra":
                break
            n += 1
        return n

    @property
    def status(self) -> str:
        if not self.support_items:
            return "none"
        if self.run_length >= 2:
            return "probable"
        if self.run_length == 1:
            return "possible"
        return "not supported"   # earlier support, later contradicted


@dataclass
class LearnerModel:
    concepts: list[str]
    params: BKTParams = field(default_factory=BKTParams)
    mastery: dict[str, float] = field(default_factory=dict)
    evidence: dict[str, MisconceptionEvidence] = field(default_factory=dict)

    def __post_init__(self):
        for c in self.concepts:
            self.mastery.setdefault(c, self.params.p_init)

    def update_concept(self, concept: str, correct: bool, item_type: str) -> float:
        g = self.params.p_guess_mc if item_type == "multiple_choice" else self.params.p_guess_free
        self.mastery[concept] = bkt_update(self.mastery[concept], correct, g, self.params)
        return self.mastery[concept]

    def is_mastered(self, concept: str) -> bool:
        return self.mastery[concept] >= self.params.mastery

    def record(self, misconception: str, item: str, kind: str):
        self.evidence.setdefault(misconception, MisconceptionEvidence()).add(item, kind)

    def status(self, misconception: str) -> str:
        ev = self.evidence.get(misconception)
        return ev.status if ev else "none"

    def snapshot(self) -> dict:
        return {
            "mastery": {c: round(p, 3) for c, p in self.mastery.items()},
            "misconceptions": {m: {"status": e.status, "support": e.support_items}
                               for m, e in self.evidence.items()},
        }
