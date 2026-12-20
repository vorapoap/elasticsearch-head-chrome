"""Load sample data into the real test Elasticsearch (docker compose up -d).

    .venv/bin/python tests/seed_es.py            # localhost:9200, elastic / changeme

Creates the same indices, aliases and documents that tests/fake_es2.py
pretends to have, so the extension can be tried by hand against a real
cluster: searches really filter, and aliases and indices can really be
added and removed. It deletes and recreates only the indices it owns.
"""
import base64
import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HOST = sys.argv[1] if len(sys.argv) > 1 else "localhost:9200"
AUTH = "Basic " + base64.b64encode(b"elastic:changeme").decode()

# the sample data lives in fake_es2.py; load it without starting its server
source = Path(__file__).with_name("fake_es2.py").read_text().split("class H(")[0]
data = {}
exec(compile(source, "fake_es2_data", "exec"), data)
DOCS, ALIAS, IDX = data["DOCS"], data["ALIAS"], data["IDX"]


def call(method, path, body=None, ndjson=False):
    payload = None
    if body is not None:
        payload = (body if ndjson else json.dumps(body)).encode()
    req = urllib.request.Request(f"http://{HOST}/{path}", data=payload, method=method)
    req.add_header("Authorization", AUTH)
    req.add_header("Content-Type", "application/x-ndjson" if ndjson else "application/json")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "DELETE":
            return {}
        raise SystemExit(f"{method} /{path} -> {e.code} {e.read()[:300]!r}")


for name, (primaries, _replicas, _count) in IDX.items():
    if name.startswith("."):
        continue  # leave system-style names alone on a real cluster
    call("DELETE", name)
    # one node, so no replicas: the cluster stays green
    call("PUT", name, {
        "settings": {"number_of_shards": primaries, "number_of_replicas": 0},
        "aliases": {a: {} for a in ALIAS.get(name, [])},
    })
    lines = ""
    for i, doc in enumerate(DOCS[name]):
        lines += json.dumps({"index": {"_index": name, "_id": str(1001 + i)}}) + "\n" + json.dumps(doc) + "\n"
    result = call("POST", "_bulk?refresh=true", lines, ndjson=True)
    print(f"{name}: {len(DOCS[name])} docs, {primaries} shard(s), aliases {ALIAS.get(name, [])}, errors={result.get('errors')}")

health = call("GET", "_cluster/health")
print("cluster:", health["cluster_name"], health["status"], f"{health['active_shards']} shards")
