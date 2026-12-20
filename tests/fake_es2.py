"""Fake 3-node cluster "prod-search" with realistic indices, for store screenshots.
   python tests/fake_es2.py [port]   (default 9202, no login)
"""
import json, sys, random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
random.seed(7)
NODES={"n1":"es-node-1","n2":"es-node-2","n3":"es-node-3"}
IDX={"logs-2026.12.18":(3,1,1843211),"logs-2026.12.19":(3,1,1920457),"logs-2026.12.20":(3,1,688102),
     "orders":(2,1,254310),"customers":(1,1,48211),"products":(1,1,9120),".kibana_1":(1,1,212)}
ALIAS={"logs-2026.12.20":["logs-today"],"orders":["sales"],"customers":["sales"]}
nl=list(NODES)
# A few documents per index, so a search for one index returns that index's own data.
DOCS={
 "orders":[{"order_id":1001,"customer":"Somchai","total":1290.5,"status":"shipped"},{"order_id":1002,"customer":"Malee","total":480.0,"status":"paid"},{"order_id":1003,"customer":"Anan","total":2210.0,"status":"shipped"},{"order_id":1004,"customer":"Kanya","total":150.0,"status":"cancelled"}],
 "customers":[{"customer_id":"C-501","name":"Somchai","city":"Bangkok","tier":"gold"},{"customer_id":"C-502","name":"Malee","city":"Chiang Mai","tier":"silver"},{"customer_id":"C-503","name":"Anan","city":"Phuket","tier":"gold"}],
 "products":[{"sku":"P-10","name":"USB-C cable","price":199.0,"stock":340},{"sku":"P-11","name":"Laptop stand","price":890.0,"stock":52},{"sku":"P-12","name":"Webcam","price":1490.0,"stock":0}],
 ".kibana_1":[{"type":"index-pattern","title":"logs-*"},{"type":"dashboard","title":"Orders overview"}],
}
for day,svc in (("18","checkout"),("19","search"),("20","auth")):
    DOCS["logs-2026.12."+day]=[{"@timestamp":f"2026-12-{day}T0{h}:1{h}:00Z","level":lvl,"service":svc,"message":msg} for h,(lvl,msg) in enumerate([("INFO","request completed in 42 ms"),("WARN","slow query: 1830 ms"),("ERROR","upstream timed out"),("INFO","cache refreshed")])]
def es_type(v): return "boolean" if isinstance(v,bool) else "long" if isinstance(v,int) else "float" if isinstance(v,float) else "date" if isinstance(v,str) and v[:4].isdigit() and "T" in v else "keyword"
def mapping(name): return {"_doc":{"properties":{k:{"type":es_type(v)} for k,v in DOCS[name][0].items()}}}
def resolve(target):
    """Index names for a search path part: a name, an alias, a pattern with *, a comma list, or all."""
    import fnmatch
    if target in ("","_all","*"): return list(IDX)
    out=[]
    for part in target.split(","):
        for name in IDX:
            if (name==part or part in ALIAS.get(name,[]) or fnmatch.fnmatch(name,part)) and name not in out: out.append(name)
    return out
def search(target, body):
    names=sorted(resolve(target), key=lambda n:(n.startswith("."), n.startswith("logs"), n!="orders", n))  # business data first
    hits=[{"_index":n,"_id":str(1001+i),"_score":1.0,"_source":doc} for n in names for i,doc in enumerate(DOCS[n])]
    start=int(body.get("from",0) or 0); size=int(body.get("size",10) if body.get("size") is not None else 10)
    return {"took":4,"timed_out":False,"_shards":{"total":len(names),"successful":len(names),"skipped":0,"failed":0},"hits":{"total":{"value":len(hits),"relation":"eq"},"max_score":1.0,"hits":hits[start:start+size]}}
def routing():
    rt={};k=0
    for name,(p,r,_) in IDX.items():
        sh={}
        for s in range(p):
            pn=nl[k%3]; rn=nl[(k+1)%3]; k+=1
            sh[str(s)]=[{"state":"STARTED","primary":True,"node":pn,"shard":s,"index":name},
                        {"state":"STARTED","primary":False,"node":rn,"shard":s,"index":name}]
        rt[name]={"shards":sh}
    return rt
def size(d): return d*612
def state():
    return {"cluster_name":"prod-search","master_node":"n1",
      "nodes":{n:{"name":NODES[n],"transport_address":f"10.0.0.{i+11}:9300","attributes":{}} for i,n in enumerate(nl)},
      "routing_table":{"indices":routing()},
      "metadata":{"indices":{name:{"state":"open","settings":{"index":{"number_of_shards":str(p),"number_of_replicas":str(r)},"index.number_of_shards":str(p)},"mappings":mapping(name),"aliases":ALIAS.get(name,[])} for name,(p,r,_) in IDX.items()}}}
def stats():
    ind={}
    for name,(p,r,d) in IDX.items():
        ind[name]={"primaries":{"docs":{"count":d,"deleted":d//200},"store":{"size_in_bytes":size(d)}},"total":{"docs":{"count":d*2,"deleted":d//100},"store":{"size_in_bytes":size(d)*2}}}
    tot=sum(p*2 for p,r,d in IDX.values())
    return {"_shards":{"total":tot,"successful":tot,"failed":0},"_all":{"primaries":{"docs":{"count":sum(v[2] for v in IDX.values())}}},"indices":ind}
def cat():
    rows=[]
    for i,(name,(p,r,d)) in enumerate(IDX.items()):
        rows.append({"health":"green","status":"open","index":name,"id":f"x{i}Ab3Kq9Ze{i}","shardsPrimary":str(p),"shardsReplica":str(r),"docsCount":str(d),"docsDeleted":str(d//200),"storeSize":f"{size(d)*2/1048576:.1f}mb","creation.date.string":f"2026-12-{10+i:02d}T08:00:00.000Z"})
    return rows
class H(BaseHTTPRequestHandler):
    def _go(self):
        p=self.path.split('?')[0].rstrip('/') or '/'
        if p=='/': d={"name":"es-node-1","cluster_name":"prod-search","version":{"number":"8.15.0"},"tagline":"You Know, for Search"}
        elif p.startswith('/_cluster/health'): d={"cluster_name":"prod-search","status":"green","number_of_nodes":3,"number_of_data_nodes":3,"active_primary_shards":14,"active_shards":28,"relocating_shards":0,"initializing_shards":0,"unassigned_shards":0}
        elif p.startswith('/_cluster/state'): d=state()
        elif p.startswith('/_nodes/stats'): d={"nodes":{n:{"name":NODES[n]} for n in nl}}
        elif p.startswith('/_nodes'): d={"cluster_name":"prod-search","nodes":{n:{"name":NODES[n],"roles":["master","data","ingest"],"transport_address":f"10.0.0.{i+11}:9300","version":"8.15.0"} for i,n in enumerate(nl)}}
        elif p.startswith('/_aliases') or p.startswith('/_alias'): d={name:{"aliases":{a:{} for a in ALIAS.get(name,[])}} for name in IDX}
        elif p.startswith('/_stats'): d=stats()
        elif p.startswith('/_cat/indices'): d=cat()
        elif p.endswith('/_search') or p=='/_search':
            try: body=json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            except Exception: body={}
            d=search(p[1:-len('/_search')] if p!='/_search' else '', body)
        else: d={}
        b=json.dumps(d).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET=do_POST=do_PUT=do_DELETE=do_HEAD=_go
    def do_OPTIONS(self):
        self.send_response(204); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','*'); self.send_header('Access-Control-Allow-Methods','*'); self.end_headers()
    def log_message(self,*a): pass
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 9202),H).serve_forever()
