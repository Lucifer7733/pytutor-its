"""Knowledge layer: the ONLY module that reads the OWL ontology.

Loads pytutor.owl into an isolated Owlready2 World, records which facts were
asserted, runs the HermiT reasoner once, and answers the tutoring engine's
questions from the reasoned ontology. Every answer that came from inference
is tagged so the explainer can say which facts were asserted and which were
inferred.
"""
from __future__ import annotations
import functools
import re
import threading
import time
from pathlib import Path
from owlready2 import World, sync_reasoner

DEFAULT_OWL = Path(__file__).resolve().parent.parent / "ontology" / "pytutor.owl"


def normalise(answer: str) -> str:
    """Canonical form for comparing learner answers: case-insensitive tokens.

    Line breaks, commas and repeated spaces are treated as separators, and
    surrounding quotes are removed, so 'Pass\nMerit', 'pass, merit' and
    "'Pass' 'Merit'" all compare equal.
    """
    tokens = re.split(r"[\s,]+", (answer or "").strip().lower())
    return " ".join(t.strip("'\"") for t in tokens if t.strip("'\""))


# Owlready2 keeps the ontology in an SQLite quadstore that is not safe for concurrent
# reads from several threads (found by the container load check, results/deployment/).
# Every public query therefore runs under one re-entrant lock per knowledge base.
def _serialised(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


ONTOLOGY_IRI = "http://pytutor.example.org/ontology#"


def load_owl(world, path):
    """Load an OWL file into `world` on any operating system.

    Owlready2 opens a file:// IRI by dropping its first seven characters, which turns
    file:///C:/... into /C:/... and fails on Windows. Passing an open file avoids path
    parsing altogether.
    """
    with open(Path(path), "rb") as f:
        return world.get_ontology(ONTOLOGY_IRI).load(fileobj=f)


class _SerialisedMeta(type):
    def __new__(mcls, name, bases, ns):
        for k, v in list(ns.items()):
            if callable(v) and not k.startswith("__"):
                ns[k] = _serialised(v)
        return super().__new__(mcls, name, bases, ns)


class OntologyKB(metaclass=_SerialisedMeta):
    kind = "ontology"

    def __init__(self, owl_path: Path | str = DEFAULT_OWL, reason: bool = True):
        self._lock = threading.RLock()
        self.world = World()
        self.onto = load_owl(self.world, owl_path)
        o = self.onto
        # Snapshot asserted facts BEFORE reasoning, for provenance tagging.
        self._asserted_direct = {c.name: {p.name for p in c.hasDirectPrerequisite}
                                 for c in o.ProgrammingConcept.instances()}
        self._asserted_types = {m.name: {t.name for t in m.is_a}
                                for m in o.Misconception.instances()}
        self.reasoning_seconds = 0.0
        self.reasoned = False
        if reason:
            t0 = time.perf_counter()
            with o:
                sync_reasoner(self.world, infer_property_values=True, debug=0)
            self.reasoning_seconds = time.perf_counter() - t0
            self.reasoned = True
        self.consistent = len(list(self.world.inconsistent_classes())) == 0

    # ------------------------------------------------------------------ helpers
    def _ind(self, name):
        ind = self.onto[name]
        if ind is None:
            raise KeyError(f"No individual named {name!r} in the ontology")
        return ind

    # ----------------------------------------------------------------- concepts
    def concepts(self) -> list[str]:
        cs = sorted(self.onto.ProgrammingConcept.instances(), key=lambda c: c.conceptOrder)
        return [c.name for c in cs]

    def concept_label(self, c: str) -> str:
        return self._ind(c).label.first() or c

    def concept_category(self, c: str) -> str:
        ind = self._ind(c)
        return "BooleanLogicConcept" if self.onto.BooleanLogicConcept in ind.is_a else "ControlFlowConcept"

    def direct_prerequisites(self, c: str) -> set[str]:
        return {p.name for p in self._ind(c).hasDirectPrerequisite}

    def prerequisites(self, c: str) -> dict[str, str]:
        """All prerequisites of c -> provenance ('asserted' or 'inferred').

        Direct prerequisites are asserted (hasDirectPrerequisite). Indirect ones
        exist only because requiresConcept is transitive; HermiT materialises
        them as requiresConcept values. Without reasoning, only direct ones exist.
        """
        ind = self._ind(c)
        out = {p: "asserted" for p in self._asserted_direct.get(c, set())}
        for p in ind.requiresConcept:
            out.setdefault(p.name, "inferred")
        return out

    # ------------------------------------------------------------ misconceptions
    def misconceptions(self) -> list[str]:
        return sorted(m.name for m in self.onto.Misconception.instances())

    def misconception(self, m: str) -> dict:
        ind = self._ind(m)
        return {
            "id": m, "code": ind.misconceptionCode, "label": ind.label.first(),
            "concept": ind.misconceptionRelatedToConcept[0].name,
            "description": ind.description, "incorrect_reasoning": ind.incorrectReasoning,
            "correct_explanation": ind.correctExplanation, "feedback": ind.feedbackText,
            "sources": list(ind.evidenceSource),
        }

    def misconception_category(self, m: str) -> tuple[str | None, str]:
        """Defined-class membership found by the reasoner (classification)."""
        ind = self._ind(m)
        for cls_name in ("BooleanLogicMisconception", "ControlFlowMisconception"):
            if self.onto[cls_name] in ind.is_a:
                prov = "asserted" if cls_name in self._asserted_types.get(m, set()) else "inferred"
                return cls_name, prov
        return None, "none"

    def implicated_prerequisites(self, m: str) -> set[str]:
        """Inferred through the property chain relatedToConcept o requiresConcept."""
        return {c.name for c in self._ind(m).implicatesPrerequisite}

    def remediation_for(self, m: str) -> list[dict]:
        acts = []
        for a in self._ind(m).misconceptionAddressedBy:
            acts.append({
                "id": a.name, "label": a.label.first(),
                "type": [t.name for t in a.is_a][0],
                "instructions": a.activityInstructions,
                "requires": sorted(c.name for c in a.activityRequiresConcept),
            })
        return acts

    def diagnostic_items_for(self, m: str) -> list[str]:
        return sorted({p.patternForItem.name for p in self._ind(m).misconceptionDiagnosedBy})

    # -------------------------------------------------------------------- items
    def items(self) -> list[str]:
        return sorted(i.name for i in self.onto.DiagnosticItem.instances())

    def item(self, q: str) -> dict:
        ind = self._ind(q)
        options = []
        for raw in sorted(getattr(ind, "itemOption", []) or []):
            key, _, text = raw.partition("|")
            options.append({"key": key, "text": text})
        return {
            "id": q, "code": ind.itemCode, "question": ind.itemQuestion,
            "correct": ind.correctAnswer,
            "type": "multiple_choice" if self.onto.MultipleChoiceItem in ind.is_a else "predict_output",
            "options": options,
            "concepts": sorted(c.name for c in ind.itemAssessesConcept),
        }

    def items_for_concept(self, c: str) -> list[str]:
        return sorted(i.name for i in self.onto.DiagnosticItem.instances()
                      if c in {x.name for x in i.itemAssessesConcept})

    def misconceptions_for_response(self, q: str, answer: str) -> list[dict]:
        """Response patterns on item q whose answer matches -> evidenced misconceptions."""
        target = normalise(answer)
        hits = []
        for p in self.onto.ResponsePattern.instances():
            if p.patternForItem.name == q and normalise(p.answerValue) == target:
                for m in p.evidencesMisconception:
                    hits.append({"misconception": m.name, "pattern": p.name})
        return hits

    # ---------------------------------------------------------- competency Qs
    def sparql(self, query: str):
        prefix = f"PREFIX : <{self.onto.base_iri}>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
        return list(self.world.sparql(prefix + query))
