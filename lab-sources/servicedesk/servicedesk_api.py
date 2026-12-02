"""Lab practice copy of a SolarWinds Service Desk style REST API (not SolarWinds software, not affiliated).

http://127.0.0.1:8100, token header "X-Samanage-Authorization: Bearer <token>" (token in servicedesk_api.cfg).
  GET /users.json  GET /users/{id}.json  POST /users.json  PUT /users/{id}.json  DELETE /users/{id}.json
  GET /groups.json
  POST|DELETE /memberships.json?group_id=G&user_id=U   (lab shortcut: the real product's calls differ)
Changes are saved to servicedesk_data.json.
"""
import configparser
import hmac
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "servicedesk_data.json")
LOCK = threading.Lock()
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "servicedesk_api.cfg"))
TOKEN = cfg.get("auth", "apiToken")
FIELDS = ("name", "email", "title", "department", "role", "disabled")


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not hmac.compare_digest(self.headers.get("X-Samanage-Authorization", "").encode(), ("Bearer " + TOKEN).encode()):
            return self.send(401, {"error": "bad token"})
        try:
            body = json.loads(raw or b"{}").get("user", {})
        except (ValueError, AttributeError):
            return self.send(400, {"error": "bad JSON"})
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        method = self.command
        with LOCK:
            with open(DATA, encoding="utf-8") as f:
                data = json.load(f)
            users = {x["id"]: x for x in data["users"]}
            code, out, changed = self.route(method, u.path, q, body, data, users)
            if changed:
                with open(DATA + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                os.replace(DATA + ".tmp", DATA)
        self.send(code, out)

    def route(self, method, path, q, body, data, users):
        missing = (404, {"error": "not found"}, False)
        if path == "/groups.json" and method == "GET":
            return 200, data["groups"], False
        if path == "/users.json" and method == "GET":
            return 200, data["users"], False
        if path == "/users.json" and method == "POST":
            email = (body.get("email") or "").lower()
            if not email:
                return 422, {"error": "email required"}, False
            if any(x["email"].lower() == email for x in data["users"]):
                return 422, {"error": "email already used"}, False
            new = {"id": str(max(int(i) for i in users) + 1), "name": "", "email": "", "title": "", "department": "",
                   "role": "Requester", "disabled": False, "group_ids": []}
            new.update({k: body[k] for k in FIELDS if body.get(k) is not None})
            data["users"].append(new)
            return 201, new, True
        m = re.fullmatch(r"/users/(\d+)\.json", path)
        if m:
            user = users.get(m.group(1))
            if user is None:
                return missing
            if method == "GET":
                return 200, user, False
            if method == "PUT":
                user.update({k: body[k] for k in FIELDS if k in body})
                return 200, user, True
            if method == "DELETE":
                data["users"].remove(user)
                return 200, {"deleted": user["id"]}, True
        if path == "/memberships.json" and method in ("POST", "DELETE"):
            user, gid = users.get(q.get("user_id")), q.get("group_id")
            if user is None or gid not in {g["id"] for g in data["groups"]}:
                return missing
            if method == "POST" and gid not in user["group_ids"]:
                user["group_ids"].append(gid)
            if method == "DELETE" and gid in user["group_ids"]:
                user["group_ids"].remove(gid)
            return 200, user, True
        return missing

    do_GET = do_POST = do_PUT = do_DELETE = handle_any


if __name__ == "__main__":
    print("Lab Service Desk API on http://127.0.0.1:8100")
    ThreadingHTTPServer(("127.0.0.1", 8100), Handler).serve_forever()
