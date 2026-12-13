"""Build the PyTutor OWL 2 ontology (pytutor.owl).

The ontology is authored here with Owlready2's ontology-oriented API so that
the build is reproducible and diff-able under version control. The generated
file is then opened in Protege for inspection, reasoning (HermiT) and
validation. Run:  python ontology/build_ontology.py
"""
from pathlib import Path
from owlready2 import (
    get_ontology, Thing, ObjectProperty, DataProperty, TransitiveProperty,
    FunctionalProperty, AllDisjoint, AllDifferent, PropertyChain, default_world,
)

IRI = "http://pytutor.example.org/ontology#"
OUT = Path(__file__).with_name("pytutor.owl")
VERSION = "1.0.0"


def build(path: Path = OUT, distinct: bool = True, world=None):
    onto = (world or default_world).get_ontology(IRI)
    with onto:
        # ---------------- Top-level classes (pairwise disjoint) -------------
        class ProgrammingConcept(Thing): pass
        class Misconception(Thing): pass
        class DiagnosticItem(Thing): pass
        class ResponsePattern(Thing): pass
        class LearningActivity(Thing): pass
        class Learner(Thing): pass
        AllDisjoint([ProgrammingConcept, Misconception, DiagnosticItem,
                     ResponsePattern, LearningActivity, Learner])

        class BooleanLogicConcept(ProgrammingConcept): pass
        class ControlFlowConcept(ProgrammingConcept): pass
        AllDisjoint([BooleanLogicConcept, ControlFlowConcept])

        class PredictOutputItem(DiagnosticItem): pass
        class MultipleChoiceItem(DiagnosticItem): pass
        AllDisjoint([PredictOutputItem, MultipleChoiceItem])

        class RemedialActivity(LearningActivity): pass
        class TruthTableActivity(RemedialActivity): pass
        class TraceTableActivity(RemedialActivity): pass
        class WorkedExampleActivity(RemedialActivity): pass

        # ---------------- Object properties ---------------------------------
        class requiresConcept(ObjectProperty, TransitiveProperty):
            domain = [ProgrammingConcept]; range = [ProgrammingConcept]
        class hasDirectPrerequisite(requiresConcept):
            domain = [ProgrammingConcept]; range = [ProgrammingConcept]
        class misconceptionRelatedToConcept(ObjectProperty):
            domain = [Misconception]; range = [ProgrammingConcept]
        class implicatesPrerequisite(ObjectProperty):
            """Inferred: a misconception about C implicates every prerequisite of C."""
            domain = [Misconception]; range = [ProgrammingConcept]
        implicatesPrerequisite.property_chain.append(
            PropertyChain([misconceptionRelatedToConcept, requiresConcept]))
        class itemAssessesConcept(ObjectProperty):
            domain = [DiagnosticItem]; range = [ProgrammingConcept]
        class patternForItem(ObjectProperty, FunctionalProperty):
            domain = [ResponsePattern]; range = [DiagnosticItem]
        class evidencesMisconception(ObjectProperty):
            domain = [ResponsePattern]; range = [Misconception]
        class misconceptionDiagnosedBy(ObjectProperty):
            domain = [Misconception]; range = [ResponsePattern]
            inverse_property = evidencesMisconception
        class addressesMisconception(ObjectProperty):
            domain = [RemedialActivity]; range = [Misconception]
        class misconceptionAddressedBy(ObjectProperty):
            domain = [Misconception]; range = [RemedialActivity]
            inverse_property = addressesMisconception
        class activityRequiresConcept(ObjectProperty):
            domain = [LearningActivity]; range = [ProgrammingConcept]
        class hasMasteredConcept(ObjectProperty):
            """Defined for completeness; runtime mastery lives in the Python learner model."""
            domain = [Learner]; range = [ProgrammingConcept]

        # ---------------- Data properties -----------------------------------
        def dprop(name, dom, rng=str, functional=False):
            bases = (DataProperty, FunctionalProperty) if functional else (DataProperty,)
            p = type(name, bases, {"namespace": onto})
            p.domain = [dom]; p.range = [rng]
            return p
        conceptOrder = dprop("conceptOrder", ProgrammingConcept, int, True)
        learningObjective = dprop("learningObjective", ProgrammingConcept)
        itemCode = dprop("itemCode", DiagnosticItem, str, True)
        itemQuestion = dprop("itemQuestion", DiagnosticItem, str, True)
        correctAnswer = dprop("correctAnswer", DiagnosticItem, str, True)
        itemOption = dprop("itemOption", MultipleChoiceItem)
        answerValue = dprop("answerValue", ResponsePattern, str, True)
        misconceptionCode = dprop("misconceptionCode", Misconception, str, True)
        description = dprop("description", Misconception, str, True)
        incorrectReasoning = dprop("incorrectReasoning", Misconception, str, True)
        correctExplanation = dprop("correctExplanation", Misconception, str, True)
        feedbackText = dprop("feedbackText", Misconception, str, True)
        evidenceSource = dprop("evidenceSource", Misconception)
        activityInstructions = dprop("activityInstructions", LearningActivity, str, True)

        # ---------------- Restrictions and defined classes ------------------
        Misconception.is_a.append(misconceptionRelatedToConcept.some(ProgrammingConcept))
        DiagnosticItem.is_a.append(itemAssessesConcept.some(ProgrammingConcept))
        ResponsePattern.is_a.append(patternForItem.exactly(1, DiagnosticItem))
        ResponsePattern.is_a.append(evidencesMisconception.some(Misconception))
        RemedialActivity.is_a.append(addressesMisconception.some(Misconception))

        class BooleanLogicMisconception(Misconception):
            equivalent_to = [Misconception & misconceptionRelatedToConcept.some(BooleanLogicConcept)]
        class ControlFlowMisconception(Misconception):
            equivalent_to = [Misconception & misconceptionRelatedToConcept.some(ControlFlowConcept)]

        # ---------------- Concepts (individuals) ----------------------------
        def concept(cls, name, label, order, objective, prereqs=()):
            c = cls(name); c.label = [label]; c.conceptOrder = order
            c.learningObjective = [objective]
            c.hasDirectPrerequisite = list(prereqs)
            return c
        comparison = concept(BooleanLogicConcept, "comparison_operators", "Comparison operators", 1,
                             "Select and evaluate comparison operators (==, !=, <, <=, >, >=).")
        boolexpr = concept(BooleanLogicConcept, "boolean_expressions", "Boolean expressions", 2,
                           "Interpret expressions that evaluate to True or False.", [comparison])
        logical = concept(BooleanLogicConcept, "logical_operators", "Logical operators (and, or, not)", 3,
                          "Evaluate compound conditions built with and, or and not.", [boolexpr])
        ifstmt = concept(ControlFlowConcept, "if_statement", "if statement", 4,
                         "Predict whether the body of an if statement runs.", [boolexpr])
        ifelse = concept(ControlFlowConcept, "if_else", "if-else", 5,
                         "Predict which of two branches runs.", [ifstmt])
        ifelif = concept(ControlFlowConcept, "if_elif_else", "if-elif-else", 6,
                         "Predict which single branch of a multi-way chain runs.", [ifelse])
        ordering = concept(ControlFlowConcept, "condition_ordering", "Order of conditions", 7,
                           "Explain why the order of elif conditions changes the result.", [ifelif, logical])

        # ---------------- Misconceptions ------------------------------------
        def misc(name, code, label, concept_, desc, wrong, right, fb, sources):
            m = Misconception(name); m.label = [label]; m.misconceptionCode = code
            m.misconceptionRelatedToConcept = [concept_]; m.description = desc
            m.incorrectReasoning = wrong; m.correctExplanation = right; m.feedbackText = fb
            m.evidenceSource = sources
            return m
        M1 = misc("M1_and_or_confusion", "M1", "Confusing and with or", logical,
                  "The learner evaluates a condition joined by 'and' as if it used 'or', or the reverse.",
                  "One true part is enough for 'and' (or: both parts are needed for 'or').",
                  "'and' is True only when both sides are True; 'or' is True when at least one side is True.",
                  "Check each side of the condition separately, then combine them: 'and' needs both to be True.",
                  ["Baron and Feitelson (2026): OR expressions harder than AND at the comprehension level (supporting, not direct, evidence)"])
        M2 = misc("M2_elif_as_independent_if", "M2", "Treating elif as an independent if", ifelif,
                  "The learner believes every elif whose condition is True also runs, as if each were a separate if.",
                  "Each true condition in the chain runs its own block.",
                  "Python runs only the FIRST branch whose condition is True, then skips the rest of the chain.",
                  "An if-elif-else chain picks exactly one branch. Once a condition is True, later elif and else lines are skipped.",
                  ["Eckert and Kautz (2026, preprint): believing a chained selection is not exited after one branch runs"])
        M3 = misc("M3_assignment_as_comparison", "M3", "Confusing = with ==", comparison,
                  "The learner treats '=' (assignment) and '==' (equality test) as interchangeable.",
                  "'x = 5' inside a condition tests whether x is 5, or 'x == 5' stores 5 in x.",
                  "'=' stores a value; '==' compares two values and produces True or False. Writing 'if x = 5:' is a SyntaxError in Python.",
                  "Read '=' as 'becomes' and '==' as 'is equal to?'. Only '==' belongs in a condition.",
                  ["Hypothesis from the design analysis; not yet supported by a verified post-2019 source"])
        M4 = misc("M4_branch_order_irrelevant", "M4", "Believing branch order does not matter", ordering,
                  "The learner believes the most specific true condition wins, wherever it appears in the chain.",
                  "Python looks for the best-matching branch.",
                  "Python tests conditions top to bottom and stops at the first True one, so a broad condition placed first hides later, narrower ones.",
                  "Trace the chain from the top. The first True condition wins, even if a later one fits 'better'.",
                  ["Eckert and Kautz (2026, preprint): believing conditions of a multi-branch statement are not checked in order"])

        # ---------------- Remedial activities -------------------------------
        def activity(cls, name, label, addresses, requires, text):
            a = cls(name); a.label = [label]; a.addressesMisconception = [addresses]
            a.activityRequiresConcept = list(requires); a.activityInstructions = text
            return a
        activity(TruthTableActivity, "A1_and_or_truth_table", "Truth table: and vs or", M1, [boolexpr],
                 "Fill in a truth table for A and B and for A or B with A, B in {True, False}, then re-evaluate the condition.")
        activity(TraceTableActivity, "A2_elif_trace", "Trace an elif chain", M2, [ifelse],
                 "Step through the chain line by line, ticking the first True condition and crossing out every branch after it.")
        activity(WorkedExampleActivity, "A3_assign_vs_compare", "Worked example: = versus ==", M3, [comparison],
                 "Compare 'y = 5' with 'y == 5' side by side, then run both in the Python shell and explain the SyntaxError for 'if y = 5:'.")
        activity(TraceTableActivity, "A4_reorder_branches", "Reorder the branches", M4, [ifelif],
                 "Predict the output, then swap two elif lines and predict again. Explain why the result changes.")

        # ---------------- Diagnostic items and response patterns -----------
        def item(cls, name, concepts, code, question, correct, options=()):
            i = cls(name); i.itemAssessesConcept = list(concepts)
            i.itemCode = code; i.itemQuestion = question; i.correctAnswer = correct
            if options: i.itemOption = list(options)
            return i
        def pattern(item_, answer, *misconceptions):
            p = ResponsePattern(f"RP_{item_.name}_{len(list(onto.search(type=ResponsePattern)))+1:02d}")
            p.patternForItem = item_; p.answerValue = answer
            p.evidencesMisconception = list(misconceptions)
            return p

        PO, MC = PredictOutputItem, MultipleChoiceItem
        PRED = "What does this program print?"
        q01 = item(PO, "Q01", [comparison], "a = 7\nb = 10\nprint(a >= b)", PRED, "False")
        q02 = item(PO, "Q02", [comparison], "x = 3\ny = x == 5\nprint(y)", PRED, "False")
        pattern(q02, "5", M3)
        q03 = item(MC, "Q03", [comparison], "x = 5\nif x = 5:\n    print('five')",
                   "What happens when Python tries to run this code?", "b",
                   ["a|It prints five", "b|Python reports a SyntaxError and runs nothing",
                    "c|It prints nothing", "d|It sets x to 5 and then prints five"])
        pattern(q03, "a", M3); pattern(q03, "d", M3)
        q04 = item(MC, "Q04", [comparison], "score = 100",
                   "Which line correctly tests whether score is equal to 100?", "b",
                   ["a|if score = 100:", "b|if score == 100:", "c|if score := 100:", "d|if score is = 100:"])
        pattern(q04, "a", M3)
        q05 = item(PO, "Q05", [boolexpr], "t = 5 > 3\nprint(t)", PRED, "True")
        q06 = item(PO, "Q06", [logical], "x = 5\nif x > 3 and x > 10:\n    print('A')\nelse:\n    print('B')", PRED, "B")
        pattern(q06, "A", M1)
        q07 = item(PO, "Q07", [logical], "x = 5\nif x > 3 or x > 10:\n    print('A')\nelse:\n    print('B')", PRED, "A")
        pattern(q07, "B", M1)
        q08 = item(PO, "Q08", [logical],
                   "age = 20\nmember = False\nif age >= 18 and member:\n    print('Enter')\nelse:\n    print('Denied')", PRED, "Denied")
        pattern(q08, "Enter", M1)
        item(PO, "Q09", [ifstmt], "x = 2\nif x > 5:\n    print('big')\nprint('done')", PRED, "done")
        item(PO, "Q10", [ifelse], "x = 7\nif x % 2 == 0:\n    print('even')\nelse:\n    print('odd')", PRED, "odd")
        item(PO, "Q15", [boolexpr], "print(10 != 10)", PRED, "False")
        item(PO, "Q16", [ifstmt], "x = 9\nif x > 5:\n    print('big')\nprint('done')", PRED, "big done")
        item(PO, "Q17", [ifelse], "n = 0\nif n > 0:\n    print('positive')\nelse:\n    print('not positive')", PRED, "not positive")
        q11 = item(PO, "Q11", [ifelif],
                   "score = 85\nif score >= 50:\n    print('Pass')\nelif score >= 80:\n    print('Merit')", PRED, "Pass")
        pattern(q11, "Pass Merit", M2); pattern(q11, "Merit", M4)
        q12 = item(PO, "Q12", [ifelif],
                   "n = 12\nif n > 10:\n    print('big')\nelif n > 5:\n    print('medium')\nelse:\n    print('small')", PRED, "big")
        pattern(q12, "big medium", M2)
        q13 = item(PO, "Q13", [ordering],
                   "temp = 30\nif temp > 10:\n    print('warm')\nelif temp > 25:\n    print('hot')\nelse:\n    print('cold')", PRED, "warm")
        pattern(q13, "warm hot", M2); pattern(q13, "hot", M4)
        q14 = item(PO, "Q14", [ordering],
                   "marks = 95\nif marks >= 40:\n    grade = 'C'\nelif marks >= 70:\n    grade = 'B'\nelif marks >= 90:\n    grade = 'A'\nprint(grade)", PRED, "C")
        pattern(q14, "A", M2, M4)   # deliberately ambiguous: both models predict 'A'

        # OWL has no unique-name assumption: declare named individuals distinct so
        # that, e.g., a response pattern linked to two items is detected as an error.
        if distinct:
            for cls in (ProgrammingConcept, Misconception, DiagnosticItem, LearningActivity):
                AllDifferent(list(cls.instances()))

    onto.metadata.comment.append(f"PyTutor ontology for Python conditional statements, version {VERSION}")
    onto.metadata.versionInfo.append(VERSION)
    onto.save(file=str(path), format="rdfxml")
    return onto


if __name__ == "__main__":
    o = build()
    print("Saved", OUT, "| classes:", len(list(o.classes())),
          "| object properties:", len(list(o.object_properties())),
          "| data properties:", len(list(o.data_properties())),
          "| individuals:", len(list(o.individuals())))
