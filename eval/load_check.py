"""Small concurrency check against a RUNNING PyTutor server.

Usage: python eval/load_check.py http://127.0.0.1:8000 [requests] [clients]
Functional capacity check on one machine only; it is not a production load test.
"""
import concurrent.futures as cf
import statistics
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
CLIENTS = int(sys.argv[3]) if len(sys.argv) > 3 else 8
PATHS = ["/", "/item/Q11", "/topic/condition_ordering", "/item/Q05"]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def hit(i):
    t = time.perf_counter()
    try:
        r = opener.open(BASE + PATHS[i % len(PATHS)], timeout=30)
        r.read()
        code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    return code, (time.perf_counter() - t) * 1000


t0 = time.perf_counter()
with cf.ThreadPoolExecutor(CLIENTS) as ex:
    res = list(ex.map(hit, range(N)))
dt = time.perf_counter() - t0
lat = sorted(ms for _, ms in res)
codes = {c: sum(1 for x, _ in res if x == c) for c in sorted({x for x, _ in res})}
print(f"{N} GET requests, {CLIENTS} concurrent clients, against {BASE}")
print(f"status codes: {codes}   throughput: {N / dt:.0f} req/s")
print(f"latency p50 {statistics.median(lat):.1f} ms  p95 {lat[int(0.95 * len(lat))]:.1f} ms  max {lat[-1]:.1f} ms")
sys.exit(0 if codes.get(200, 0) == N else 1)
