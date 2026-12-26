"""Fake 3-node cluster "prod-search" with realistic indices, for store screenshots.
   python tests/fake_es2.py [port]   (default 9202, no login)
"""
import json, math, sys, random, time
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
def mapping(name): return {"order" if MODE in ("typed","renamed") else "_doc":{"properties":{k:{"type":es_type(v)} for k,v in DOCS[name][0].items()}}}
def resolve(target):
    """Index names for a search path part: a name, an alias, a pattern with *, a comma list, or all."""
    import fnmatch
    if target in ("","_all","*"): return list(IDX)
    out=[]
    for part in target.split(","):
        for name in IDX:
            if (name==part or part in ALIAS.get(name,[]) or fnmatch.fnmatch(name,part)) and name not in out: out.append(name)
    return out
def matches(doc, q):
    """A small part of the query DSL, enough for the Browser and Structured Query tabs."""
    import fnmatch
    if not isinstance(q, dict) or not q: return True
    kind, arg = next(iter(q.items()))
    def values(field): return [str(v).lower() for k, v in doc.items() if field in ("_all", "*", None) or k == field]
    def one(spec, *keys):  # {"field": "x"} or {"field": {"query"/"value": "x"}}
        field, v = next(iter(spec.items()))
        if isinstance(v, dict): v = next((v[k] for k in keys if k in v), "")
        return field, str(v).lower()
    if kind == "match_all": return True
    if kind == "bool":
        as_list = lambda x: x if isinstance(x, list) else [x] if x else []
        must, should, must_not = (as_list(arg.get(k)) for k in ("must", "should", "must_not"))
        must = must + as_list(arg.get("filter"))
        return all(matches(doc, c) for c in must) and not any(matches(doc, c) for c in must_not) and (not should or bool(must) or any(matches(doc, c) for c in should))
    if kind in ("term", "match", "match_phrase"):
        field, v = one(arg, "query", "value")
        return any(v == x or v in x.split() for x in values(field))
    if kind in ("prefix", "match_phrase_prefix"):
        field, v = one(arg, "value", "query")
        return any(x.startswith(v) for x in values(field))
    if kind == "wildcard":
        field, v = one(arg, "value", "wildcard")
        return any(fnmatch.fnmatch(x, v) for x in values(field))
    if kind == "fuzzy":
        field, v = one(arg, "value")
        return any(v in x for x in values(field))
    if kind == "query_string":
        v = str(arg.get("query", "")).lower().strip("*")
        return any(v in x for x in values(arg.get("default_field")))
    if kind == "range":
        field, limits = next(iter(arg.items()))
        if field not in doc: return False
        x = doc[field]
        def cmp(limit):
            try: return (float(x) > float(limit)) - (float(x) < float(limit))
            except (TypeError, ValueError): return (str(x) > str(limit)) - (str(x) < str(limit))
        return all(test(cmp(limits[k])) for k, test in (("gt", lambda c: c > 0), ("gte", lambda c: c >= 0), ("lt", lambda c: c < 0), ("lte", lambda c: c <= 0), ("from", lambda c: c >= 0), ("to", lambda c: c <= 0)) if limits.get(k) is not None)
    if kind == "exists": return arg.get("field") in doc
    if kind == "missing": return arg.get("field") not in doc
    return True
def search(target, body):
    names=sorted(resolve(target), key=lambda n:(n.startswith("."), n.startswith("logs"), n!="orders", n))  # business data first
    hits=[{"_index":n,"_id":str(1001+i),"_score":1.0,"_source":doc} for n in names for i,doc in enumerate(DOCS[n]) if matches(doc, body.get("query"))]
    # typed: Elasticsearch 6 with its own type name. renamed: the same index on 7, where hits say _doc.
    if MODE in ("typed","renamed"):
        for hit in hits: hit["_type"]="order" if MODE=="typed" else "_doc"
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
MODE="ok"      # ok | trouble (yellow, full disk, rejections) | partial (_nodes/stats and _stats refused) | down (every API refused)
               # | nostate (_cluster/state refused) | typed, renamed (document types, see search)
START=time.time()
COUNTS={}      # requests per path, read with GET /__counts
def node_stats():
    t=time.time()-START; bad=MODE=="trouble"; out={}; gb=1024**3
    for i,n in enumerate(nl):
        free=[310,420,12 if bad else 280][i]*gb
        ops=int(t*(140+30*i)+400*math.sin(t/9+i)+500); q=int(t*(60+20*i)+150*math.sin(t/6+i)+200)
        out[n]={"name":NODES[n],"timestamp":int(time.time()*1000),"roles":["master","data","ingest"],
          "os":{"cpu":{"percent":[34,41,97 if bad else 28][i],"load_average":{"1m":[2.1,2.8,17.4 if bad else 1.6][i]}}},
          "jvm":{"uptime_in_millis":int(t*1000)+86400000,"mem":{"heap_used_percent":[52,61,88 if bad else 47][i]}},
          "fs":{"total":{"total_in_bytes":1000*gb if i<2 else 500*gb,"available_in_bytes":free}},
          "thread_pool":{"write":{"rejected":int(t*3) if bad and i==2 else 0},"search":{"rejected":0}},
          "breakers":{"parent":{"tripped":4 if bad and i==0 else 0}},
          "indices":{"indexing":{"index_total":ops,"index_time_in_millis":int(ops*0.8)},"search":{"query_total":q,"query_time_in_millis":q*6}}}
    return {"nodes":out}
EXPLAIN={"index":"orders","shard":0,"primary":False,"unassigned_info":{"reason":"NODE_LEFT","details":"node_left [n4]"},"can_allocate":"no",
  "allocate_explanation":"Elasticsearch isn't allowed to allocate this shard to any of the nodes in the cluster.",
  "node_allocation_decisions":[
    {"node_name":"es-node-1","deciders":[{"decider":"same_shard","decision":"NO","explanation":"a copy of this shard is already allocated to this node [[orders][0], node[n1]]"}]},
    {"node_name":"es-node-2","deciders":[{"decider":"filter","decision":"NO","explanation":"node does not match index setting [index.routing.allocation.require] filters [box:\"hot\"]"}]},
    {"node_name":"es-node-3","deciders":[{"decider":"disk_threshold","decision":"NO","explanation":"the node is above the low watermark cluster setting, having less than the minimum required free space <b>12gb</b>"}]}]}
class H(BaseHTTPRequestHandler):
    def _go(self):
        p=self.path.split('?')[0].rstrip('/') or '/'
        global MODE
        code=200
        COUNTS[p]=COUNTS.get(p,0)+1
        if p=='/__mode': MODE=self.path.split('?')[1]; d={"mode":MODE}
        elif p=='/__counts': d=COUNTS
        elif (MODE=="partial" and p.startswith(('/_nodes/stats','/_stats'))) or (MODE=="nostate" and p=='/_cluster/state') or (MODE=="down" and p!='/'): code=403; d={"error":{"type":"security_exception","reason":"action is unauthorized"},"status":403}
        elif p=='/_all': d={n:{"aliases":{a:{} for a in ALIAS.get(n,[])},"mappings":next(iter(mapping(n).values())),"settings":{}} for n in IDX}
        elif p=='/_cluster/settings': d={"persistent":{},"transient":{},"defaults":{"cluster":{"routing":{"allocation":{"disk":{"threshold_enabled":"true","watermark":{"low":"85%","high":"90%","flood_stage":"95%","low.max_headroom":"200GB","high.max_headroom":"150GB","flood_stage.max_headroom":"100GB"}}}},"max_shards_per_node":"1000"}}}
        elif p=='/_cluster/allocation/explain': d=EXPLAIN
        elif p=='/_cat/allocation': d=[{"node":NODES[n],"shards":str([10,9,9][i])} for i,n in enumerate(nl)]
        elif p=='/_cat/master': d=[{"id":"n1"}]
        elif p=='/_cat/shards': d=[{"index":"orders","shard":"0","prirep":"p","state":"STARTED","unassigned.reason":None}]+[{"index":"orders" if i<2 else "customers","shard":str(i%2),"prirep":"r","state":"UNASSIGNED","unassigned.reason":"NODE_LEFT"} for i in range(4)]
        elif p=='/': d={"name":"es-node-1","cluster_name":"prod-search","version":{"number":"8.15.0"},"tagline":"You Know, for Search"}
        elif p.startswith('/_cluster/health'): d={"cluster_name":"prod-search","status":"yellow" if MODE=="trouble" else "green","number_of_nodes":3,"number_of_data_nodes":3,"active_primary_shards":14,"active_shards":24 if MODE=="trouble" else 28,"relocating_shards":0,"initializing_shards":0,"unassigned_shards":4 if MODE=="trouble" else 0,"number_of_pending_tasks":0}
        elif p.startswith('/_cluster/state'): d=state()
        elif p.startswith('/_nodes/stats'): d=node_stats()
        elif p.startswith('/_nodes'): d={"cluster_name":"prod-search","nodes":{n:{"name":NODES[n],"roles":["master","data","ingest"],"transport_address":f"10.0.0.{i+11}:9300","version":"8.15.0","os":{"allocated_processors":8}} for i,n in enumerate(nl)}}
        elif p.startswith('/_aliases') or p.startswith('/_alias'): d={name:{"aliases":{a:{} for a in ALIAS.get(name,[])}} for name in IDX}
        elif p.startswith('/_stats'): d=stats()
        elif p.startswith('/_cat/indices'): d=cat()
        elif p.endswith('/_search') or p=='/_search':
            try: body=json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            except Exception: body={}
            d=search(p[1:-len('/_search')] if p!='/_search' else '', body)
        else: d={}
        b=json.dumps(d).encode()
        self.send_response(code); self.send_header('Content-Type','application/json'); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET=do_POST=do_PUT=do_DELETE=do_HEAD=_go
    def do_OPTIONS(self):
        self.send_response(204); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','*'); self.send_header('Access-Control-Allow-Methods','*'); self.end_headers()
    def log_message(self,*a): pass
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 9202),H).serve_forever()
