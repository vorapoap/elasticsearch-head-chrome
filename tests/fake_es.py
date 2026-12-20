"""Fake cluster that requires Basic elastic:changeme and logs every request.
   python tests/fake_es.py <port> <logfile>   (tests/run.py starts it on 9201)
"""
import base64, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LOG=open(sys.argv[2],'a')
GOOD='Basic '+base64.b64encode(b'elastic:changeme').decode()
class H(BaseHTTPRequestHandler):
    def _go(self):
        a=self.headers.get('Authorization')
        ok = a==GOOD
        LOG.write(json.dumps({'m':self.command,'p':self.path,'auth':a,'ok':ok})+'\n'); LOG.flush()
        if self.command=='OPTIONS':
            self.send_response(204); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','*'); self.send_header('Access-Control-Allow-Methods','*'); self.end_headers(); return
        if not ok:
            body=b'{"error":"unauthorized","status":401}'
            self.send_response(401); self.send_header('Content-Type','application/json'); self.send_header('Access-Control-Allow-Origin','*')
            self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        p=self.path.split('?')[0]
        if p in ('/',''): d={"name":"n1","cluster_name":"fake-cluster","version":{"number":"8.15.0"},"tagline":"You Know, for Search"}
        elif p.startswith('/_cluster/health'): d={"cluster_name":"fake-cluster","status":"green","number_of_nodes":1,"active_shards":1,"active_primary_shards":1,"relocating_shards":0,"initializing_shards":0,"unassigned_shards":0}
        elif p.startswith('/_cluster/state'): d={"cluster_name":"fake-cluster","master_node":"n1","nodes":{"n1":{"name":"n1","transport_address":"127.0.0.1:9300","attributes":{}}},"routing_table":{"indices":{"logs":{"shards":{"0":[{"state":"STARTED","primary":True,"node":"n1","shard":0,"index":"logs"}]}}}},"metadata":{"indices":{"logs":{"state":"open","settings":{"index":{"number_of_shards":"1","number_of_replicas":"0"}},"mappings":{},"aliases":[]}}}}
        elif p.startswith('/_nodes/stats'): d={"nodes":{"n1":{"name":"n1"}}}
        elif p.startswith('/_nodes'): d={"cluster_name":"fake-cluster","nodes":{"n1":{"name":"n1","roles":["master","data"],"transport_address":"127.0.0.1:9300","version":"8.15.0"}}}
        elif p.startswith('/_alias'): d={"logs":{"aliases":{}}}
        elif p.startswith('/_stats'): d={"_shards":{"total":1},"_all":{"primaries":{"docs":{"count":3},"store":{"size_in_bytes":1000}},"total":{"docs":{"count":3},"store":{"size_in_bytes":1000}}},"indices":{"logs":{"primaries":{"docs":{"count":3},"store":{"size_in_bytes":1000}},"total":{"docs":{"count":3},"store":{"size_in_bytes":1000}}}}}
        else: d={}
        body=json.dumps(d).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Access-Control-Allow-Origin','*')
        self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    do_GET=do_POST=do_PUT=do_DELETE=do_HEAD=do_OPTIONS=_go
    def log_message(self,*a): pass
ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()
