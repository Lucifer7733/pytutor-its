"""E6/S1: add misconception M5 to BOTH knowledge bases as content only, then run the
unchanged engine on its new items. Writes results/e6_s1_verification.json."""
import json, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from owlready2 import World
from pytutor.knowledge import OntologyKB, load_owl
from pytutor.tutor import Tutor
from baseline.baseline_kb import BaselineKB

tmp = Path(tempfile.mkdtemp())
# --- ontology: content-only change (what a Protégé user would add) ---
w = World(); o = load_owl(w, ROOT / "ontology/pytutor.owl")
with o:
    m5 = o.Misconception("M5_opposite_if_as_else"); m5.label = ["Treating if-not-C as else"]
    m5.misconceptionCode = "M5"; m5.misconceptionRelatedToConcept = [o.if_else]
    m5.description = "Learner treats 'if C: A' followed by 'if not C: B' as if/else, ignoring that A may change C."
    m5.incorrectReasoning = "The second if is just an else."; m5.correctExplanation = "Each if is tested separately, after the previous block has run."
    m5.feedbackText = "Re-check the second condition using the values after the first block ran."
    m5.evidenceSource = ["Eckert and Kautz (2026, preprint)"]
    code1 = "x = 1\nif x > 0:\n    x = -5\n    print('first')\nif not x > 0:\n    print('second')"
    code2 = "n = 3\nif n < 5:\n    n = 10\n    print('low')\nif not n < 5:\n    print('high')"
    for name, code, corr, wrong in (("Q18", code1, "first second", "first"), ("Q19", code2, "low high", "low")):
        q = o.PredictOutputItem(name); q.itemAssessesConcept = [o.if_else]; q.itemCode = code
        q.itemQuestion = "What does this program print?"; q.correctAnswer = corr
        p = o.ResponsePattern(f"RP_{name}_M5"); p.patternForItem = q; p.answerValue = wrong; p.evidencesMisconception = [m5]
    a = o.TraceTableActivity("A5_retest_condition"); a.label = ["Re-test the condition"]
    a.addressesMisconception = [m5]; a.activityRequiresConcept = [o.if_statement]
    a.activityInstructions = "Write the value of the variable after each block, then evaluate the second condition."
owl5 = tmp / "pytutor_m5.owl"; o.save(file=str(owl5))
# --- baseline: same content as JSON records ---
d = json.loads((ROOT / "baseline/content.json").read_text())
d["misconceptions"].append({"id": "M5_opposite_if_as_else", "code": "M5", "label": "Treating if-not-C as else", "concept": "if_else",
    "description": m5.description, "incorrect_reasoning": m5.incorrectReasoning, "correct_explanation": m5.correctExplanation,
    "feedback": m5.feedbackText, "sources": ["Eckert and Kautz (2026, preprint)"]})
for name, code, corr, wrong in (("Q18", code1, "first second", "first"), ("Q19", code2, "low high", "low")):
    d["items"].append({"id": name, "code": code, "question": "What does this program print?", "correct": corr,
                       "type": "predict_output", "options": [], "concepts": ["if_else"]})
    d["patterns"].append({"id": f"RP_{name}_M5", "item": name, "answer": wrong, "misconceptions": ["M5_opposite_if_as_else"]})
d["activities"].append({"id": "A5_retest_condition", "label": "Re-test the condition", "type": "TraceTableActivity",
    "addresses": ["M5_opposite_if_as_else"], "requires": ["if_statement"], "instructions": "Write the value..."})
json5 = tmp / "content_m5.json"; json5.write_text(json.dumps(d))
from sim.interpreters import run_actual
out = {"actual_outputs": {"Q18": run_actual(code1), "Q19": run_actual(code2)}}
for name, kb in (("ontology", OntologyKB(owl5)), ("baseline", BaselineKB(json5))):
    t = Tutor(kb); s = t.new_session()
    r1 = t.step(s, "Q18", "first"); r2 = t.step(s, "Q19", "low")
    out[name] = {"consistent": kb.consistent, "Q18": r1["candidates"], "status_after_2": r2["feedback"][0]["status"],
                 "next": r2["recommendation"]["action"], "activity": r2["recommendation"].get("activity", {}).get("id"),
                 "category": kb.misconception_category("M5_opposite_if_as_else")}
out["python_lines_changed"] = 0
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results/e6_s1_verification.json").write_text(json.dumps(out, indent=2)); print(json.dumps(out, indent=1))
