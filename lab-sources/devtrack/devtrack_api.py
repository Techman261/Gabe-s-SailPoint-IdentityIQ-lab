"""DevTrack mock REST API for the IdentityIQ Web Services connector lab.

Serves fake users and groups from devtrack_data.json on http://127.0.0.1:8095.
Requires HTTP Basic auth (credentials in devtrack_api.cfg; defaults below).

Endpoints
  GET    /api/health                      -> {"status": "ok"}
  GET    /api/users                       -> {"users": [...]}
  GET    /api/users/{id}                  -> user
  POST   /api/users                       -> create user (JSON body)
  PUT    /api/users/{id}                  -> update user fields
  DELETE /api/users/{id}                  -> delete user
  POST   /api/users/{id}/groups/{groupId} -> add group membership
  DELETE /api/users/{id}/groups/{groupId} -> remove group membership
  GET    /api/groups                      -> {"groups": [...]}
Changes are written back to devtrack_data.json.
"""
import base64
import configparser
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(HERE, "devtrack_data.json")
CFG_FILE = os.path.join(HERE, "devtrack_api.cfg")
LOCK = threading.Lock()

cfg = configparser.ConfigParser()
cfg.read(CFG_FILE)
API_USER = cfg.get("auth", "username", fallback="iiq-svc")
API_PASS = cfg.get("auth", "password", fallback="CHANGE_ME")
EXPECTED_AUTH = "Basic " + base64.b64encode(f"{API_USER}:{API_PASS}".encode()).decode()


def load():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, DATA_FILE)


class Handler(BaseHTTPRequestHandler):
    server_version = "DevTrack/1.0"

    def _send(self, code, body=None):
        payload = json.dumps(body if body is not None else {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _authorized(self):
        if self.headers.get("Authorization") == EXPECTED_AUTH:
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="DevTrack"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return {}

    def _route(self, method):
        if not self._authorized():
            return
        path = self.path.split("?", 1)[0].rstrip("/")
        with LOCK:
            data = load()
            users = {u["id"]: u for u in data["users"]}
            group_ids = {g["id"] for g in data["groups"]}

            if method == "GET" and path == "/api/health":
                return self._send(200, {"status": "ok"})
            if method == "GET" and path == "/api/users":
                return self._send(200, {"users": data["users"]})
            if method == "GET" and path == "/api/groups":
                return self._send(200, {"groups": data["groups"]})

            m = re.fullmatch(r"/api/users/([^/]+)", path)
            if m:
                uid = m.group(1)
                if method == "GET":
                    return self._send(200, users[uid]) if uid in users else self._send(404, {"error": "not found"})
                if method == "PUT":
                    if uid not in users:
                        return self._send(404, {"error": "not found"})
                    for k, v in self._body().items():
                        if k not in ("id",):
                            users[uid][k] = v
                    save(data)
                    return self._send(200, users[uid])
                if method == "DELETE":
                    if uid not in users:
                        return self._send(404, {"error": "not found"})
                    data["users"] = [u for u in data["users"] if u["id"] != uid]
                    save(data)
                    return self._send(200, {"deleted": uid})

            if method == "POST" and path == "/api/users":
                b = self._body()
                uid = b.get("id") or "u" + (b.get("employeeId") or b.get("username", "new"))
                if uid in users:
                    return self._send(409, {"error": "exists"})
                user = {"id": uid, "username": b.get("username", uid), "employeeId": b.get("employeeId", ""),
                        "firstName": b.get("firstName", ""), "lastName": b.get("lastName", ""),
                        "email": b.get("email", ""), "status": b.get("status", "active"),
                        "groups": [g for g in b.get("groups", []) if g in group_ids]}
                data["users"].append(user)
                save(data)
                return self._send(201, user)

            m = re.fullmatch(r"/api/users/([^/]+)/groups/([^/]+)", path)
            if m and method in ("POST", "DELETE"):
                uid, gid = m.groups()
                if uid not in users or gid not in group_ids:
                    return self._send(404, {"error": "not found"})
                groups = users[uid].setdefault("groups", [])
                if method == "POST" and gid not in groups:
                    groups.append(gid)
                if method == "DELETE" and gid in groups:
                    groups.remove(gid)
                save(data)
                return self._send(200, users[uid])

        return self._send(404, {"error": "no route", "path": path})

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8095), Handler)
    print(f"DevTrack mock API on http://127.0.0.1:8095 (basic auth user: {API_USER})")
    srv.serve_forever()
