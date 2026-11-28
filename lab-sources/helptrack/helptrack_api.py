"""HelpTrack: mock help-desk / ticketing REST API for the IdentityIQ ticket-fulfillment lab.

HelpTrack fulfils access to a pretend "Finance Ledger" system by ticket: IdentityIQ opens a ticket,
a help-desk agent closes it, and only then does the Finance Ledger account change.

Runs on http://127.0.0.1:8096 with HTTP Basic auth (credentials in helptrack_api.cfg).

Endpoints
  GET  /api/health                  -> {"status": "ok"}
  GET  /api/groups                  -> {"groups": [...]}        Finance Ledger access levels
  GET  /api/accounts                -> {"accounts": [...]}      fulfilled Finance Ledger accounts
  GET  /api/accounts/{id}           -> account
  GET  /api/tickets[?status=open]   -> {"tickets": [...]}
  GET  /api/tickets/{id}            -> ticket
  POST /api/tickets                 -> open a ticket (JSON body, see below); returns the ticket
  POST /api/tickets/{id}/close      -> agent fulfils the ticket and applies it to the accounts
  POST /api/tickets/{id}/reject     -> agent rejects the ticket (no change)

Ticket body: {"action": "Create Account" | "Add Entitlement" | "Remove Entitlement" |
              "Disable Account" | "Enable Account" | "Delete Account",
              "account", "employeeId", "username", "displayName", "email", "group" or "groups"}
Data is kept in helptrack_data.json.
"""
import base64
import configparser
import json
import os
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(HERE, "helptrack_data.json")
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "helptrack_api.cfg"))
USER = cfg.get("auth", "username", fallback="iiq-svc")
PASS = cfg.get("auth", "password", fallback="CHANGE_ME")
EXPECTED = "Basic " + base64.b64encode(f"{USER}:{PASS}".encode()).decode()
LOCK = threading.Lock()
ACTIONS = {"Create Account", "Add Entitlement", "Remove Entitlement", "Disable Account", "Enable Account", "Delete Account"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, DATA_FILE)


def as_list(v):
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return [x for x in v if x]
    return [x.strip() for x in str(v).strip("[]").split(",") if x.strip()]


def apply_ticket(d, t):
    """Fulfil a closed ticket against the Finance Ledger accounts."""
    accts = {a["id"]: a for a in d["accounts"]}
    gids = {g["id"] for g in d["groups"]}
    a = accts.get(t["account"])
    if t["action"] == "Create Account":
        if a is None:
            a = {"id": t["account"], "username": t.get("username") or t["account"], "employeeId": t.get("employeeId", ""),
                 "displayName": t.get("displayName", ""), "email": t.get("email", ""), "status": "active", "groups": []}
            d["accounts"].append(a)
        for g in as_list(t.get("groups")):
            if g in gids and g not in a["groups"]:
                a["groups"].append(g)
    elif a is None:
        raise ValueError("account not found: %s" % t["account"])
    elif t["action"] == "Add Entitlement":
        for g in as_list(t.get("groups")):
            if g in gids and g not in a["groups"]:
                a["groups"].append(g)
    elif t["action"] == "Remove Entitlement":
        a["groups"] = [g for g in a["groups"] if g not in as_list(t.get("groups"))]
    elif t["action"] == "Disable Account":
        a["status"] = "disabled"
    elif t["action"] == "Enable Account":
        a["status"] = "active"
    elif t["action"] == "Delete Account":
        d["accounts"] = [x for x in d["accounts"] if x["id"] != a["id"]]


class Handler(BaseHTTPRequestHandler):
    server_version = "HelpTrack/1.0"

    def send(self, code, body):
        b = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return {}

    def route(self, method):
        if self.headers.get("Authorization") != EXPECTED:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="HelpTrack"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        path, _, query = self.path.partition("?")
        path = path.rstrip("/")
        with LOCK:
            d = load()
            if method == "GET" and path == "/api/health":
                return self.send(200, {"status": "ok"})
            if method == "GET" and path == "/api/groups":
                return self.send(200, {"groups": d["groups"]})
            if method == "GET" and path == "/api/accounts":
                return self.send(200, {"accounts": d["accounts"]})
            m = re.fullmatch(r"/api/accounts/([^/]+)", path)
            if method == "GET" and m:
                a = next((x for x in d["accounts"] if x["id"] == m.group(1)), None)
                return self.send(200, a) if a else self.send(404, {"error": "not found"})
            if method == "GET" and path == "/api/tickets":
                want = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("status")
                return self.send(200, {"tickets": [t for t in d["tickets"] if not want or t["status"] == want]})
            m = re.fullmatch(r"/api/tickets/([^/]+)", path)
            if method == "GET" and m:
                t = next((x for x in d["tickets"] if x["id"] == m.group(1)), None)
                return self.send(200, t) if t else self.send(404, {"error": "not found"})
            if method == "POST" and path == "/api/tickets":
                b = self.body()
                if b.get("action") not in ACTIONS:
                    return self.send(400, {"error": "unknown action", "allowed": sorted(ACTIONS)})
                account = b.get("account") or ("a" + str(b.get("employeeId") or b.get("username") or "new"))
                groups = as_list(b.get("groups")) + as_list(b.get("group"))
                existing = next((a for a in d["accounts"] if a["id"] == account), None)
                t = {"id": "HT-%d" % d["next"], "status": "open", "action": b["action"], "account": account,
                     "employeeId": b.get("employeeId") or (existing or {}).get("employeeId", ""),
                     "username": b.get("username") or (existing or {}).get("username", ""),
                     "displayName": b.get("displayName") or (existing or {}).get("displayName", ""),
                     "email": b.get("email") or (existing or {}).get("email", ""),
                     "groups": groups, "opened": now(), "closed": None,
                     "summary": "%s for %s%s" % (b["action"], b.get("displayName") or account,
                                                 (" (" + ", ".join(groups) + ")") if groups else "")}
                d["next"] += 1
                d["tickets"].append(t)
                save(d)
                # Echo account fields so IdentityIQ can record the pending account.
                resp = dict(t)
                resp.update({"ticketId": t["id"], "id": account,
                             "status": (existing or {}).get("status", "pending"),
                             "groups": (existing or {}).get("groups", [])})
                return self.send(201, resp)
            m = re.fullmatch(r"/api/tickets/([^/]+)/(close|reject)", path)
            if method == "POST" and m:
                t = next((x for x in d["tickets"] if x["id"] == m.group(1)), None)
                if not t:
                    return self.send(404, {"error": "not found"})
                if t["status"] != "open":
                    return self.send(409, {"error": "ticket is " + t["status"]})
                if m.group(2) == "close":
                    try:
                        apply_ticket(d, t)
                    except ValueError as e:
                        return self.send(409, {"error": str(e)})
                    t["status"] = "closed"
                else:
                    t["status"] = "rejected"
                t["closed"] = now()
                save(d)
                return self.send(200, t)
        return self.send(404, {"error": "no route", "path": path})

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")


if __name__ == "__main__":
    print("HelpTrack mock ticketing API on http://127.0.0.1:8096")
    ThreadingHTTPServer(("127.0.0.1", 8096), Handler).serve_forever()
