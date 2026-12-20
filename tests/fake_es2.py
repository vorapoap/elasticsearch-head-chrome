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
      "metadata":{"indices":{name:{"state":"open","settings":{"index":{"number_of_shards":str(p),"number_of_replicas":str(r)},"index.number_of_shards":str(p)},"mappings":{},"aliases":ALIAS.get(name,[])} for name,(p,r,_) in IDX.items()}}}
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
        elif p.endswith('/_search') or p=='/_search': d={"took":4,"timed_out":False,"_shards":{"total":2,"successful":2,"skipped":0,"failed":0},"hits":{"total":{"value":3,"relation":"eq"},"hits":[{"_index":"orders","_id":"1001","_score":1.0,"_source":{"order_id":1001,"customer":"Somchai","total":1290.5,"status":"shipped"}},{"_index":"orders","_id":"1002","_score":1.0,"_source":{"order_id":1002,"customer":"Malee","total":480.0,"status":"paid"}},{"_index":"orders","_id":"1003","_score":1.0,"_source":{"order_id":1003,"customer":"Anan","total":2210.0,"status":"shipped"}}]}}
        else: d={}
        b=json.dumps(d).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET=do_POST=do_PUT=do_DELETE=do_HEAD=_go
    def do_OPTIONS(self):
        self.send_response(204); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','*'); self.send_header('Access-Control-Allow-Methods','*'); self.end_headers()
    def log_message(self,*a): pass
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 9202),H).serve_forever()
