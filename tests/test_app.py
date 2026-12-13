"""Web interface: routing, input validation, escaping and CSRF."""
import re
import pytest
from app.app import create_app


@pytest.fixture()
def client(kb):
    app = create_app(kb)
    app.testing = True
    return app.test_client()


def _csrf(client, path="/item/Q01"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def test_home_and_item_pages(client):
    assert client.get("/").status_code == 200
    page = client.get("/item/Q11").get_data(as_text=True)
    assert "score = 85" in page and "Check my answer" in page


def test_unknown_item_is_404(client):
    assert client.get("/item/Q99").status_code == 404


def test_answer_shows_diagnosis_and_explanation(client):
    tok = _csrf(client, "/item/Q11")
    html = client.post("/answer/Q11", data={"answer": "Pass\nMerit", "csrf": tok}).get_data(as_text=True)
    assert "M2" in html and "possible" in html and "Why PyTutor decided this" in html and "inferred" in html


def test_missing_csrf_rejected(client):
    client.get("/")
    assert client.post("/answer/Q01", data={"answer": "False"}).status_code == 400


def test_overlong_answer_rejected(client):
    tok = _csrf(client)
    assert client.post("/answer/Q01", data={"answer": "x" * 501, "csrf": tok}).status_code == 400


def test_learner_input_is_escaped(client):
    tok = _csrf(client)
    html = client.post("/answer/Q01", data={"answer": "<script>alert(1)</script>", "csrf": tok}).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_topic_readiness_page(client):
    html = client.get("/topic/condition_ordering").get_data(as_text=True)
    assert "Not yet" in html and "through another prerequisite" in html


def test_security_headers_present(client):
    h = client.get("/").headers
    assert "script-src 'none'" in h["Content-Security-Policy"]
    assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"


def test_unknown_topic_and_activity_rejected(client):
    tok = _csrf(client)
    assert client.get("/topic/not_a_concept").status_code == 404
    assert client.post("/activity/not_a_misconception", data={"csrf": tok}).status_code == 404


def test_state_changing_routes_reject_get(client):
    assert client.get("/answer/Q01").status_code == 405
    assert client.get("/reset").status_code == 405


def test_empty_answer_rejected(client):
    tok = _csrf(client)
    assert client.post("/answer/Q01", data={"answer": "   ", "csrf": tok}).status_code == 400


def test_concurrent_requests_do_not_fail():
    """Regression: Owlready2's SQLite store failed under concurrent threads (HTTP 500).
    Fixed by serialising OntologyKB queries; found by the container load check."""
    import concurrent.futures as cf
    from app.app import create_app
    from pytutor.knowledge import OntologyKB
    app = create_app(OntologyKB())
    paths = ["/", "/item/Q11", "/topic/condition_ordering", "/item/Q05"] * 25

    def hit(p):
        with app.test_client() as c:
            return c.get(p).status_code

    with cf.ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(hit, paths))
    assert codes.count(200) == len(paths), {c: codes.count(c) for c in set(codes)}


def test_session_store_is_bounded():
    from app import app as appmod
    from pytutor.knowledge import OntologyKB
    app = appmod.create_app(OntologyKB())
    old = appmod.MAX_SESSIONS
    appmod.MAX_SESSIONS = 5
    try:
        for _ in range(12):
            with app.test_client() as c:
                assert c.get("/").status_code == 200
        assert len(app.extensions["pytutor_sessions"]) <= 5
    finally:
        appmod.MAX_SESSIONS = old
