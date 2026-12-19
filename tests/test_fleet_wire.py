"""Integration: lose the response on real loopback sockets at the acceptance boundary."""
import json
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scripts.fleet_dispatch import Fleet


def test_cut_after_accept(tmp_path, monkeypatch):
    nodes, servers, posts, ledger = [], [], [], {}
    aid = str(uuid.uuid4())

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            assert self.path == "/v1/fleet/capacity"
            self.send_json(dict(slots=1, accounts=[dict(id=aid,room=1,health="ready",plan="paid")]))

        def do_POST(self):
            obj = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pair = (self.server.server_port, obj["idempotency_key"])
            if self.path == "/v1/images/generations":
                posts.append(pair)
                ledger[pair] = str(uuid.uuid4())
                self.connection.shutdown(socket.SHUT_RDWR)
                self.connection.close()
                return
            assert self.path == "/v1/fleet/lookup"
            self.send_json(dict(id=ledger[pair],status="completed"))

    try:
        for i in range(2):
            s = ThreadingHTTPServer(("127.0.0.1",0), Handler)
            servers.append(s)
            threading.Thread(target=s.serve_forever,daemon=True).start()
            nodes.append(dict(name=str(i),url=f"http://127.0.0.1:{s.server_port}",token_env="HUB_WIRE_TEST"))
        monkeypatch.setenv("HUB_WIRE_TEST","synthetic")
        def submit(key):
            return Fleet(tmp_path/"db",nodes).submit(key,{"prompt":"local wire test"})
        assert submit("first-cut")["status"]=="unconfirmed"
        assert submit("second-cut")["status"]=="unconfirmed"
        for key in ("first-cut","second-cut"):
            assert submit(key)["status"]=="completed"
        assert len(posts)==2 and len(set(p for p,_ in posts))==2
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()
