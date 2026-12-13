"""PyTutor web interface (Flask).

Run:  python app/app.py   then open http://127.0.0.1:5000
Set PYTUTOR_KB=baseline to run the same interface on the rule-based baseline.
"""
from __future__ import annotations
from collections import OrderedDict
import os
import secrets
import sys
from pathlib import Path
from flask import Flask, abort, redirect, render_template, request, session, url_for

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pytutor.knowledge import OntologyKB          # noqa: E402
from pytutor.recommender import recommend, readiness  # noqa: E402
from pytutor.tutor import Tutor, PLACEMENT        # noqa: E402
from baseline.baseline_kb import BaselineKB       # noqa: E402

MAX_ANSWER = 500
MAX_SESSIONS = 1000   # oldest anonymous session is dropped beyond this (bounds memory use)


def create_app(kb=None) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secrets.token_hex(32), MAX_CONTENT_LENGTH=4096,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    kb = kb or (BaselineKB() if os.environ.get("PYTUTOR_KB") == "baseline" else OntologyKB())
    tutor = Tutor(kb)
    sessions: OrderedDict[str, dict] = OrderedDict()   # in-memory only; nothing is stored on disk
    app.extensions["pytutor_sessions"] = sessions

    def current():
        sid = session.get("sid")
        if sid not in sessions:
            sid = secrets.token_urlsafe(16)
            session["sid"] = sid
            sessions[sid] = tutor.new_session()
            sessions[sid]["csrf"] = secrets.token_urlsafe(16)
            while len(sessions) > MAX_SESSIONS:
                sessions.popitem(last=False)
        return sessions[sid]

    def check_csrf(s):
        if request.form.get("csrf") != s["csrf"]:
            abort(400)

    def concept_rows(s):
        lm = s["learner"]
        return [{"id": c, "label": kb.concept_label(c), "p": lm.mastery[c], "mastered": lm.is_mastered(c),
                 "category": kb.concept_category(c)} for c in kb.concepts()]

    @app.after_request
    def security_headers(resp):
        # Defence in depth: no external scripts, no framing, no MIME sniffing, no referrer leakage.
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'none'; frame-ancestors 'none'; form-action 'self'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.context_processor
    def inject():
        return {"kb_kind": kb.kind}

    @app.get("/")
    def index():
        s = current()
        rec = recommend(kb, s["learner"], s)
        return render_template("index.html", concepts=concept_rows(s), rec=rec,
                               placement_done=all(q in s["attempted"] for q in PLACEMENT),
                               placement_next=next((q for q in PLACEMENT if q not in s["attempted"]), None),
                               misconceptions=s["learner"].snapshot()["misconceptions"],
                               mlabels={m: kb.misconception(m) for m in kb.misconceptions()},
                               csrf=s["csrf"])

    @app.get("/item/<qid>")
    def item(qid):
        if qid not in kb.items():
            abort(404)
        s = current()
        return render_template("item.html", item=kb.item(qid), csrf=s["csrf"],
                               placement=qid in PLACEMENT and qid not in s["attempted"],
                               labels={c: kb.concept_label(c) for c in kb.concepts()})

    @app.post("/answer/<qid>")
    def answer(qid):
        if qid not in kb.items():
            abort(404)
        s = current()
        check_csrf(s)
        ans = request.form.get("answer", "")
        if not ans.strip() or len(ans) > MAX_ANSWER:
            abort(400)
        result = tutor.step(s, qid, ans)
        rec = result["recommendation"]
        remaining = [q for q in PLACEMENT if q not in s["attempted"]]
        if qid in PLACEMENT and remaining:   # placement quiz not finished: keep its fixed order
            rec = {"action": "placement", "item": remaining[0], "rule": 0, "facts": []}
        return render_template("feedback.html", r=result, item=kb.item(qid), rec=rec,
                               activity=rec.get("activity"), csrf=s["csrf"],
                               concepts=concept_rows(s),
                               mlabel=(kb.misconception(rec["misconception"]) if rec.get("misconception") else None),
                               clabel=(kb.concept_label(rec["concept"]) if rec.get("concept") else None))

    @app.post("/activity/<mid>")
    def activity_done(mid):
        if mid not in kb.misconceptions():
            abort(404)
        s = current()
        check_csrf(s)
        tutor.complete_activity(s, mid)
        rec = recommend(kb, s["learner"], s)
        return redirect(url_for("item", qid=rec["item"]) if rec.get("item") else url_for("index"))

    @app.get("/topic/<cid>")
    def topic(cid):
        if cid not in kb.concepts():
            abort(404)
        s = current()
        rd = readiness(kb, s["learner"], cid)
        items = [q for q in kb.items_for_concept(cid) if q not in s["attempted"]] or kb.items_for_concept(cid)
        return render_template("topic.html", rd=rd, label=kb.concept_label(cid), first=items[0],
                               labels={c: kb.concept_label(c) for c in kb.concepts()})

    @app.post("/reset")
    def reset():
        s = current()
        check_csrf(s)
        sessions.pop(session.get("sid"), None)
        session.clear()
        return redirect(url_for("index"))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
