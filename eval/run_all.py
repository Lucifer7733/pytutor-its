"""Technical evaluation of PyTutor. Run:  python eval/run_all.py

Writes results/*.json and figures/*.png. Every number in the report's
evaluation section comes from this script. Sections marked SIMULATED use
simulated learners, not human participants.
"""
from __future__ import annotations
import itertools
import json
import platform
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import owlready2  # noqa: E402
from pytutor.knowledge import OntologyKB, normalise, load_owl  # noqa: E402
from pytutor.competency import evaluate as eval_cqs  # noqa: E402
from pytutor.learner_model import (LearnerModel, BKTParams, bkt_update,  # noqa: E402
                                   MisconceptionEvidence)
from pytutor.recommender import readiness  # noqa: E402
from pytutor.tutor import Tutor  # noqa: E402
from baseline.baseline_kb import BaselineKB  # noqa: E402
from sim.interpreters import predict, run_actual, MODELS  # noqa: E402
from sim.learners import simulate_answer, slip_variants, run_session  # noqa: E402

RES, FIG = ROOT / "results", ROOT / "figures"
RES.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
SEED = 20261125
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def save(name, obj):
    (RES / f"{name}.json").write_text(json.dumps(obj, indent=2, default=str))


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 3), round(r, 3), round(f, 3)


# ----------------------------------------------------------------- E0 environment
def e0_env():
    import flask, subprocess
    java = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr.splitlines()
    env = {"python": platform.python_version(), "owlready2": owlready2.VERSION, "flask": flask.__version__,
           "java": next((l for l in java if "version" in l), ""), "platform": platform.platform(), "seed": SEED}
    save("e0_environment", env); return env


# ------------------------------------------------------------- E1 ontology quality
def e1_ontology():
    kb = OntologyKB()
    o = kb.onto
    times = []
    for _ in range(5):
        k = OntologyKB(); times.append(k.reasoning_seconds)
    out = {
        "classes": len(list(o.classes())),
        "defined_classes": sum(1 for c in o.classes() if c.equivalent_to),
        "object_properties": len(list(o.object_properties())),
        "data_properties": len(list(o.data_properties())),
        "individuals": len(list(o.individuals())),
        "individuals_by_class": {c: len(list(o[c].instances())) for c in
                                 ("ProgrammingConcept", "Misconception", "DiagnosticItem", "ResponsePattern", "LearningActivity")},
        "asserted_triples": len(list(OntologyKB(reason=False).world.get_triples())),
        "consistent": kb.consistent,
        "reasoning_seconds_mean": round(statistics.mean(times), 3),
        "reasoning_seconds_runs": [round(t, 3) for t in times],
        "inferred": {
            "prerequisite_pairs_asserted": sum(len(kb.direct_prerequisites(c)) for c in kb.concepts()),
            "prerequisite_pairs_total": sum(len(kb.prerequisites(c)) for c in kb.concepts()),
            "implicatesPrerequisite_pairs": sum(len(kb.implicated_prerequisites(m)) for m in kb.misconceptions()),
            "misconceptions_classified": {m: kb.misconception_category(m) for m in kb.misconceptions()},
        },
    }
    save("e1_ontology", out); return out


# ------------------------------------------------------------ E2 competency Qs
def e2_cqs():
    with_r = eval_cqs(OntologyKB()); without = eval_cqs(OntologyKB(reason=False))
    out = {"with_reasoner": with_r, "without_reasoner": without,
           "pass_with": sum(r["pass"] for r in with_r), "pass_without": sum(r["pass"] for r in without),
           "total": len(with_r)}
    save("e2_cqs", out); return out


# ---------------------------------------- E3a KB patterns vs executable models
def e3a_patterns(kb):
    rows, per = [], defaultdict(lambda: Counter())
    for q in kb.items():
        it = kb.item(q)
        if it["type"] != "predict_output":
            continue
        truth = defaultdict(set)   # response -> misconceptions predicting it
        for m in MODELS:
            p = predict(m, it["code"])
            if p is not None and normalise(p) != normalise(it["correct"]):
                truth[normalise(p)].add(m)
        responses = {normalise(it["correct"]): ("correct", set())}
        for r, ms in truth.items():
            responses[r] = ("misconception", ms)
        for s in slip_variants(it["code"], it["correct"]):
            if normalise(s) not in responses:
                responses[normalise(s)] = ("slip", set())
        for r, (kind, ms) in responses.items():
            got = {h["misconception"] for h in kb.misconceptions_for_response(q, r)}
            rows.append({"item": q, "response": r, "kind": kind, "expected": sorted(ms), "got": sorted(got)})
            for m in MODELS:
                e, g = m in ms, m in got
                per[m]["tp" if e and g else "fp" if g else "fn" if e else "tn"] += 1
    metrics = {m: dict(zip(("precision", "recall", "f1"), prf(c["tp"], c["fp"], c["fn"])), **c) for m, c in per.items()}
    kinds = Counter(r["kind"] for r in rows)
    slips_flagged = sum(1 for r in rows if r["kind"] == "slip" and r["got"])
    out = {"responses": len(rows), "by_kind": kinds, "per_misconception": metrics,
           "slips_misdiagnosed": slips_flagged, "rows": rows}
    save("e3a_patterns_vs_models", out); return out


# -------------------------------- E3b SIMULATED learners: single vs repeated evidence
def classify(kb, held, rng, slip, consistency):
    order = kb.items()
    lm = LearnerModel(kb.concepts())
    single = set()
    for q in order:
        ans, _, _ = simulate_answer(kb, q, held, rng, slip, consistency)
        it = kb.item(q)
        correct = (ans == it["correct"]) if it["type"] == "multiple_choice" else normalise(ans) == normalise(it["correct"])
        cands = set() if correct else {h["misconception"] for h in kb.misconceptions_for_response(q, ans)}
        single |= cands
        for m in cands:
            lm.record(m, q, "support")
        if correct:
            for m in kb.misconceptions():
                if q in kb.diagnostic_items_for(m):
                    lm.record(m, q, "contra")
    repeated = {m for m in kb.misconceptions() if lm.status(m) == "probable"}
    ever = {m for m, ev in lm.evidence.items() if _ever_probable(ev)}
    return single, repeated, ever


def _ever_probable(ev: MisconceptionEvidence):
    run = 0
    for _, k in ev.events:
        run = 0 if k == "contra" else run + 1
        if run >= 2:
            return True
    return False


def e3b_simulation(kb, n=1000):
    grid = {}
    detail = None
    for slip, cons in itertools.product((0.05, 0.10, 0.20), (0.6, 0.8, 1.0)):
        rng = random.Random(SEED)
        counts = {r: defaultdict(Counter) for r in ("single", "repeated")}
        for _ in range(n):
            held = {m for m in kb.misconceptions() if rng.random() < 0.3}
            single, repeated, _ = classify(kb, held, rng, slip, cons)
            for rule, pred in (("single", single), ("repeated", repeated)):
                for m in kb.misconceptions():
                    t, p = m in held, m in pred
                    counts[rule][m]["tp" if t and p else "fp" if p else "fn" if t else "tn"] += 1
        res = {}
        for rule, per in counts.items():
            res[rule] = {m: dict(zip(("precision", "recall", "f1"), prf(c["tp"], c["fp"], c["fn"])), **c)
                         for m, c in per.items()}
            tot = sum((per[m] for m in per), Counter())
            res[rule]["micro"] = dict(zip(("precision", "recall", "f1"), prf(tot["tp"], tot["fp"], tot["fn"])))
        grid[f"slip={slip},consistency={cons}"] = res
        if (slip, cons) == (0.10, 0.8):
            detail = res
    out = {"n_learners_per_condition": n, "prevalence": 0.3, "items_per_learner": len(kb.items()),
           "grid": grid, "default_condition": detail}
    save("e3b_simulated_evidence_rule", out); return out


# -------------------------------------------------- E4 equivalence (SIMULATED)
def e4_equivalence(kb, bkb, n=500):
    same, steps = 0, 0
    for seed in range(n):
        traces = []
        for k in (kb, bkb):
            rng = random.Random(SEED + seed)
            held = {m for m in k.misconceptions() if rng.random() < 0.3}
            tr, _ = run_session(k, held, rng, max_steps=60)
            traces.append(tr)
        same += traces[0] == traces[1]
        steps += len(traces[0])
    out = {"sessions": n, "identical_traces": same, "decisions_compared": steps}
    save("e4_equivalence", out); return out


# ------------------------------------------ E5 ablation: what does inference change?
def e5_ablation(kb, kb_nr, n=500):
    # (a) learner-chosen navigation: every mastery state x every target concept
    cs = kb.concepts(); diff = 0; total = 0; examples = []
    for bits in itertools.product((False, True), repeat=len(cs)):
        lm = LearnerModel(cs)
        for c, b in zip(cs, bits):
            lm.mastery[c] = 0.99 if b else 0.1
        for target in cs:
            total += 1
            a, b2 = readiness(kb, lm, target)["ready"], readiness(kb_nr, lm, target)["ready"]
            if a != b2:
                diff += 1
                if len(examples) < 3:
                    examples.append({"target": target, "mastered": [c for c, x in zip(cs, bits) if x]})
    # (b) adaptive sessions (SIMULATED): decisions that differ with and without reasoning
    rule_counts = {"reasoned": Counter(), "unreasoned": Counter()}
    differing_sessions = 0; support_tool_missing = 0; feedback_events = 0
    for seed in range(n):
        traces = {}
        for name, k in (("reasoned", kb), ("unreasoned", kb_nr)):
            rng = random.Random(SEED + seed)
            held = {m for m in k.misconceptions() if rng.random() < 0.3}
            tr, s = run_session(k, held, rng, max_steps=60)
            traces[name] = tr
            for row in tr:
                rule_counts[name][row["next"]] += 1
        differing_sessions += traces["reasoned"] != traces["unreasoned"]
    t = Tutor(kb_nr)
    for m in kb.misconceptions():
        cat, _ = kb_nr.misconception_category(m)
        feedback_events += 1
        support_tool_missing += cat is None
    out = {"navigation_cases": total, "navigation_verdicts_differ": diff, "navigation_examples": examples,
           "sessions": n, "sessions_with_different_decisions": differing_sessions,
           "next_action_counts": {k: dict(v) for k, v in rule_counts.items()},
           "misconceptions_without_support_tool_when_unreasoned": support_tool_missing,
           "note": "Rule-4 sequencing never differs: curriculum order already respects prerequisites."}
    save("e5_inference_ablation", out); return out


# --------------------------------------------------- E6 extensibility / cost of rules
def e6_extensibility():
    import ast, inspect
    from baseline import baseline_kb
    src = inspect.getsource(baseline_kb)
    tree = ast.parse(src)
    reimpl = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            body_src = ast.get_source_segment(src, node)
            if "REIMPLEMENTS" in body_src:
                lines = [l for l in body_src.splitlines() if l.strip() and not l.strip().startswith("#")]
                reimpl[node.name] = len(lines)
    # Scenario S1 (add a misconception with items, patterns, activity): content-only in BOTH systems.
    s1 = {"ontology_python_lines_changed": 0, "baseline_python_lines_changed": 0,
          "ontology_content_added": "1 Misconception, 2 DiagnosticItems, 2 ResponsePatterns, 1 RemedialActivity (Protege or build script)",
          "baseline_content_added": "the same objects as JSON records"}
    # Scenario S2 (new inference rule: an activity's full requirement set includes its prerequisites' prerequisites)
    s2_owl = "activityRequiresConcept.property_chain.append(PropertyChain([activityRequiresConcept, requiresConcept]))"
    s2_py = '''def activity_requirements(self, a):
    req = set(self.a[a]["requires"])
    for c in list(req):
        req |= set(self.prerequisites(c))
    return req'''
    out = {"baseline_reimplementation_lines": reimpl, "baseline_reimplementation_total": sum(reimpl.values()),
           "S1_add_misconception": s1,
           "S2_add_inference_rule": {"ontology_axioms_added": 1, "ontology_python_lines_changed": 0,
                                     "baseline_python_lines_added": len(s2_py.splitlines()),
                                     "owl_change": s2_owl, "baseline_change": s2_py}}
    # Verify S2 really works with the reasoner, on a copy
    from owlready2 import World, sync_reasoner, PropertyChain
    w = World(); o = load_owl(w, ROOT / "ontology" / "pytutor.owl")
    with o:
        o.activityRequiresConcept.property_chain.append(PropertyChain([o.activityRequiresConcept, o.requiresConcept]))
        sync_reasoner(w, infer_property_values=True, debug=0)
    out["S2_verified_inferred_requirements_A4"] = sorted(c.name for c in o.A4_reorder_branches.activityRequiresConcept)
    save("e6_extensibility", out); return out


# ---------------------------------------------------------------- E7 latency
def e7_latency(kb, bkb, n=1000):
    out = {}
    t0 = time.perf_counter(); OntologyKB(); start_onto = time.perf_counter() - t0
    t0 = time.perf_counter(); BaselineKB(); start_base = time.perf_counter() - t0
    for name, k in (("ontology", kb), ("baseline", bkb)):
        rng = random.Random(SEED); t = Tutor(k); s = t.new_session(); times = []
        items = k.items()
        for i in range(n):
            if i % 40 == 0:
                s = t.new_session()
            q = rng.choice(items)
            ans, _, _ = simulate_answer(k, q, {m for m in k.misconceptions() if rng.random() < 0.3}, rng)
            t1 = time.perf_counter(); t.step(s, q, ans); times.append((time.perf_counter() - t1) * 1000)
        times.sort()
        out[name] = {"steps": n, "p50_ms": round(times[n // 2], 2), "p95_ms": round(times[int(n * .95)], 2),
                     "max_ms": round(times[-1], 2)}
    out["startup_seconds"] = {"ontology_load_and_reason": round(start_onto, 2), "baseline_load": round(start_base, 3)}
    save("e7_latency", out); return out


# ------------------------------------------------------------- E8 BKT behaviour
def e8_bkt():
    prm = BKTParams()
    seqs = {"all correct": [1] * 6, "wrong, then correct": [0, 0, 1, 1, 1, 1], "alternating": [1, 0, 1, 0, 1, 0]}
    traj = {}
    for name, seq in seqs.items():
        p, ps = prm.p_init, [prm.p_init]
        for c in seq:
            p = bkt_update(p, bool(c), prm.p_guess_free, prm); ps.append(round(p, 3))
        traj[name] = ps
    sens = []
    for l0, tr, g in itertools.product((0.1, 0.3, 0.5), (0.1, 0.2, 0.3), (0.1, 0.25)):
        q = BKTParams(p_init=l0, p_transit=tr)
        p, k = l0, 0
        while p < q.mastery and k < 20:
            p = bkt_update(p, True, g, q); k += 1
        sens.append({"p_init": l0, "p_transit": tr, "p_guess": g, "correct_answers_to_mastery": k})
    out = {"params": prm.__dict__, "trajectories": traj, "sensitivity": sens}
    save("e8_bkt", out); return out


# ------------------------------------ E9 adaptive sessions (SIMULATED, pessimistic)
def e9_sessions(kb, n=1000):
    rng0 = random.Random(SEED)
    by_k = defaultdict(list); remed_ok = remed_all = 0; completed = 0
    for i in range(n):
        rng = random.Random(SEED + 10_000 + i)
        held = {m for m in kb.misconceptions() if rng.random() < 0.3}
        tr, s = run_session(kb, held, rng, max_steps=60)
        done = tr[-1]["next"] == "complete"
        completed += done
        by_k[len(held)].append((len(tr), done))
        for row in tr:
            for m in row.get("remediated", []):
                remed_all += 1; remed_ok += m in held
    out = {"learners": n, "completed_within_60": completed,
           "by_number_of_misconceptions": {k: {"learners": len(v), "completed": sum(d for _, d in v),
                                               "median_steps": statistics.median(x for x, _ in v)}
                                           for k, v in sorted(by_k.items())},
           "remediations": remed_all, "remediations_for_held_misconception": remed_ok,
           "note": "Simulated learners never lose a misconception (no learning effect modelled)."}
    save("e9_sessions", out); return out


# ------------------------------------------------------------------ figures
def figures(e3b, e8):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": MUTED,
                         "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED})
    # Figure: precision of single vs repeated evidence rule, per misconception
    d = e3b["default_condition"]
    ms = ["M1_and_or_confusion", "M2_elif_as_independent_if", "M3_assignment_as_comparison", "M4_branch_order_irrelevant"]
    labels = ["M1\nand vs or", "M2\nelif as if", "M3\n= vs ==", "M4\nbranch order"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    for ax, metric, title in zip(axes, ("precision", "recall"), ("Precision", "Recall")):
        x = range(len(ms)); w = 0.36
        a = [d["single"][m][metric] for m in ms]; b = [d["repeated"][m][metric] for m in ms]
        ax.bar([i - w/2 - 0.01 for i in x], a, w, color=BLUE, label="one matching answer")
        ax.bar([i + w/2 + 0.01 for i in x], b, w, color=ORANGE, label="two in a row (PyTutor rule)")
        for i, (u, v) in enumerate(zip(a, b)):
            ax.text(i - w/2 - 0.01, u + 0.02, f"{u:.2f}", ha="center", fontsize=8, color=INK)
            ax.text(i + w/2 + 0.01, v + 0.02, f"{v:.2f}", ha="center", fontsize=8, color=INK)
        ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=9)
        ax.set_ylim(0, 1.12); ax.set_title(title, loc="left", color=INK, fontsize=11)
        ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    axes[0].legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, -0.14), ncol=2)
    fig.tight_layout(); fig.savefig(FIG / "fig_evidence_rule.png", dpi=200); plt.close(fig)

    # Figure: BKT trajectories
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    colours = [BLUE, ORANGE, "#00b894"]
    for (name, ps), c in zip(e8["trajectories"].items(), colours):
        ax.plot(range(len(ps)), ps, color=c, lw=2, marker="o", ms=5, label=name)
    ax.axhline(0.95, color=MUTED, lw=1, ls="--"); ax.text(6.05, 0.95, "mastery 0.95", va="center", fontsize=8, color=MUTED)
    ax.set_xlabel("Responses on the concept"); ax.set_ylabel("P(mastered)"); ax.set_ylim(0, 1.05)
    ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout(); fig.savefig(FIG / "fig_bkt.png", dpi=200); plt.close(fig)


if __name__ == "__main__":
    kb, kb_nr, bkb = OntologyKB(), OntologyKB(reason=False), BaselineKB()
    print("E0", e0_env())
    e1 = e1_ontology(); print("E1", {k: v for k, v in e1.items() if k != "individuals_by_class"})
    e2 = e2_cqs(); print("E2", e2["pass_with"], e2["pass_without"], e2["total"])
    e3a = e3a_patterns(kb); print("E3a", e3a["responses"], dict(e3a["by_kind"]), e3a["slips_misdiagnosed"],
                                 {m[:2]: (v["precision"], v["recall"]) for m, v in e3a["per_misconception"].items()})
    e3b = e3b_simulation(kb); print("E3b default", {r: e3b["default_condition"][r]["micro"] for r in ("single", "repeated")})
    e4 = e4_equivalence(kb, bkb); print("E4", e4)
    e5 = e5_ablation(kb, kb_nr); print("E5", {k: v for k, v in e5.items() if k != "next_action_counts"})
    e6 = e6_extensibility(); print("E6", e6["baseline_reimplementation_lines"], e6["S2_verified_inferred_requirements_A4"])
    e7 = e7_latency(kb, bkb); print("E7", e7)
    e8 = e8_bkt(); print("E8", e8["trajectories"])
    e9 = e9_sessions(kb); print("E9", {k: v for k, v in e9.items()})
    figures(e3b, e8)
    print("done")
