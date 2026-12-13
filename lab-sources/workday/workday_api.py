"""Lab practice copy of a Workday style REST API (not Workday software, not affiliated). Read-only.

http://127.0.0.1:8101, tenant "lab". OAuth2 client credentials (client in workday_api.cfg):
  POST /ccx/oauth2/lab/token        grant_type=client_credentials, client_id/client_secret in the form or Basic auth
  GET  /ccx/api/v1/lab/workers      ?limit=100&offset=0  ->  {"total": N, "data": [worker, ...]}
  GET  /ccx/api/v1/lab/workers/{id}
Workers are read from workday_data.json (made by seed.py).
"""
import base64
import configparser
import hmac
import json
import os
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "workday_data.json")
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "workday_api.cfg"))
CLIENT_ID, CLIENT_SECRET = cfg.get("oauth", "clientId"), cfg.get("oauth", "clientSecret")
TOKENS = {}  # token -> expiry time
API = "/ccx/api/v1/lab"


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode() if n else "").items()}
        cid, sec = form.get("client_id", ""), form.get("client_secret", "")
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                cid, _, sec = base64.b64decode(auth[6:]).decode().partition(":")
                cid, sec = unquote(cid), unquote(sec)
            except ValueError:
                return self.send(400, {"error": "invalid_request"})
        if urlsplit(self.path).path != "/ccx/oauth2/lab/token":
            return self.send(404, {"error": "not found"})
        if form.get("grant_type") != "client_credentials":
            return self.send(400, {"error": "unsupported_grant_type"})
        if not (hmac.compare_digest(cid.encode(), CLIENT_ID.encode()) and hmac.compare_digest(sec.encode(), CLIENT_SECRET.encode())):
            return self.send(401, {"error": "invalid_client"})
        tok = secrets.token_urlsafe(32)
        TOKENS[tok] = time.time() + 3600
        self.send(200, {"access_token": tok, "token_type": "Bearer", "expires_in": 3600})

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        tok = auth[7:] if auth.startswith("Bearer ") else ""
        if TOKENS.get(tok, 0) < time.time():
            return self.send(401, {"error": "invalid_token"})
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        with open(DATA, encoding="utf-8") as f:
            workers = json.load(f)["workers"]
        if u.path == API + "/workers":
            limit, offset = int(q.get("limit", 20)), int(q.get("offset", 0))
            return self.send(200, {"total": len(workers), "data": workers[offset:offset + min(limit, 100)]})
        m = re.fullmatch(API + r"/workers/([0-9a-f]{32})", u.path)
        if m:
            w = next((x for x in workers if x["id"] == m.group(1)), None)
            return self.send(200, w) if w else self.send(404, {"error": "not found"})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    print("Lab Workday API on http://127.0.0.1:8101")
    ThreadingHTTPServer(("127.0.0.1", 8101), Handler).serve_forever()
