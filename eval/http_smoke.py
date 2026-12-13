"""End-to-end HTTP smoke test against a RUNNING PyTutor server (e.g. the container).

Usage: python eval/http_smoke.py http://127.0.0.1:8000
Uses only the standard library. Checks a real learner path through the web interface:
home page, security headers, CSRF rejection, a misconception diagnosis (Q11 "Pass Merit" -> M2),
remediation, topic readiness, and the 500-character input limit. Exits non-zero on any failure.
"""
import http.cookiejar
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar),
                                     urllib.request.ProxyHandler({}))
results = []


def req(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    t = time.perf_counter()
    try:
        r = opener.open(BASE + path, body, timeout=30)
        code, html, hdr = r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        code, html, hdr = e.code, e.read().decode(errors="replace"), e.headers
    return code, html, hdr, (time.perf_counter() - t) * 1000


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def csrf(html):
    m = re.search(r'name="csrf" value="([^"]+)"', html)
    return m.group(1) if m else ""


code, html, hdr, ms = req("/")
check("GET / returns 200", code == 200, f"{ms:.0f} ms")
for h in ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
    check(f"header {h} present", h in hdr, hdr.get(h, "missing")[:60])

code, html, _, _ = req("/item/Q11")
token = csrf(html)
check("GET /item/Q11 shows the item with a CSRF token", code == 200 and "score = 85" in html and bool(token))

code, _, _, _ = req("/answer/Q11", {"answer": "Pass Merit", "csrf": "forged"})
check("POST with a forged CSRF token is rejected", code in (400, 403), f"HTTP {code}")

code, html, _, ms = req("/answer/Q11", {"answer": "Pass Merit", "csrf": token})
check("Q11 'Pass Merit' is diagnosed as M2 (elif treated as if)", code == 200 and "M2" in html, f"{ms:.0f} ms")
check("feedback shows provenance labels", "inferred" in html and "observed" in html)
check("one answer gives status 'possible' and a confirmatory item (Q12) is chosen", "possible" in html and "Next item Q12" in html)

code, html, _, _ = req("/item/Q12")
code, html, _, _ = req("/answer/Q12", {"answer": "big medium", "csrf": csrf(html)})
check("second matching answer raises M2 to 'probable' and offers the remedial activity",
      code == 200 and "probable" in html and "I have done this activity" in html)
code, html, _, _ = req("/activity/M2_elif_as_independent_if", {"csrf": csrf(html)})
check("completing the activity is accepted", code in (200, 302), f"HTTP {code}")

code, html, _, _ = req("/topic/condition_ordering")
check("topic readiness page for 'Order of conditions' loads", code == 200 and "prerequisite" in html.lower())

code, _, _, _ = req("/item/Q11")
code, _, _, _ = req("/answer/Q11", {"answer": "x" * 501, "csrf": token})
check("answer over 500 characters is rejected", code in (400, 413), f"HTTP {code}")

code, _, _, _ = req("/item/NOPE")
check("unknown item returns 404", code == 404, f"HTTP {code}")

print(f"\n{sum(results)}/{len(results)} checks passed against {BASE}")
sys.exit(0 if all(results) else 1)
