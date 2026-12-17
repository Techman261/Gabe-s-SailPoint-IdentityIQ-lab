"""Lab mock of an Okta organisation's management API (a subset of /api/v1), for IdentityIQ's Okta connector.

Runs on http://127.0.0.1:8097. Auth: header "Authorization: SSWS <token>" (token in okta_mock.cfg).
Data: okta_data.json (users, groups, apps, memberships, app assignments). Not affiliated with Okta.

Implemented: users (list/get/me/create/update/lifecycle), user groups & apps, groups (list/get/members,
add/remove member), apps (list/get/users, assign/unassign user), meta schema/types, logs (empty). Unknown paths return 404
and are printed, so missing calls are easy to spot.
"""
import configparser
import json
import os
import re
import secrets
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(HERE, "okta_data.json")
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "okta_mock.cfg"))
TOKEN = cfg.get("auth", "apiToken", fallback="CHANGE_ME")
BASE = "http://127.0.0.1:8097"
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def load():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, DATA_FILE)


def user_out(u):
    o = {k: u.get(k) for k in ("id", "status", "created", "activated", "statusChanged", "lastLogin",
                               "lastUpdated", "passwordChanged")}
    o["type"] = {"id": "oty-default"}
    o["profile"] = u["profile"]
    o["credentials"] = {"provider": {"type": "OKTA", "name": "OKTA"}}
    o["_links"] = {"self": {"href": f"{BASE}/api/v1/users/{u['id']}"}}
    return o


def group_out(g):
    return {"id": g["id"], "created": g["created"], "lastUpdated": g["lastUpdated"],
            "lastMembershipUpdated": g["lastUpdated"], "objectClass": ["okta:user_group"],
            "type": g["type"], "profile": {"name": g["name"], "description": g.get("description", "")},
            "_links": {"self": {"href": f"{BASE}/api/v1/groups/{g['id']}"}}}


def app_out(a):
    return {"id": a["id"], "name": a["name"], "label": a["label"], "status": a.get("status", "ACTIVE"),
            "created": a["created"], "lastUpdated": a["lastUpdated"], "signOnMode": a.get("signOnMode", "SAML_2_0"),
            "features": [], "_links": {"self": {"href": f"{BASE}/api/v1/apps/{a['id']}"}}}


def find_user(d, key):
    for u in d["users"]:
        if key in (u["id"], u["profile"].get("login")):
            return u
    return None


def match_filter(obj_profile, obj, flt):
    """Very small Okta filter support: a eq "v" [or|and ...]; unknown clauses pass."""
    if not flt:
        return True
    ors = re.split(r"\s+or\s+", flt)
    for clause in ors:
        ok = True
        for part in re.split(r"\s+and\s+", clause):
            m = re.match(r'\(?\s*([\w.]+)\s+eq\s+"([^"]*)"\s*\)?', part.strip())
            if not m:
                continue
            field, val = m.groups()
            field = field.replace("profile.", "")
            have = obj.get(field, obj_profile.get(field))
            if str(have) != val:
                ok = False
        if ok:
            return True
    return False


class H(BaseHTTPRequestHandler):
    server_version = "OktaLabMock/1.0"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.log_date_time_string(), fmt % args), flush=True)

    def send(self, code, body=None, link_next=None):
        b = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("X-Rate-Limit-Limit", "600")
        self.send_header("X-Rate-Limit-Remaining", "599")
        self.send_header("X-Rate-Limit-Reset", str(int(datetime.now(timezone.utc).timestamp()) + 60))
        link = f'<{BASE}{self.path}>; rel="self"'
        if link_next:
            link += f', <{link_next}>; rel="next"'
        self.send_header("Link", link)
        self.end_headers()
        if b:
            self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return {}

    def page(self, items, qs, path):
        limit = int((qs.get("limit") or ["200"])[0])
        after = (qs.get("after") or [None])[0]
        start = 0
        if after:
            ids = [i["id"] for i in items]
            start = ids.index(after) + 1 if after in ids else 0
        chunk = items[start:start + limit]
        nxt = None
        if start + limit < len(items) and chunk:
            nxt = f"{BASE}{path}?limit={limit}&after={chunk[-1]['id']}"
        return chunk, nxt

    def route(self, method):
        if self.headers.get("Authorization") != f"SSWS {TOKEN}":
            return self.send(401, {"errorCode": "E0000011", "errorSummary": "Invalid token provided"})
        u = urlparse(self.path)
        path, qs = u.path.rstrip("/"), parse_qs(u.query)
        flt = (qs.get("filter") or qs.get("search") or [""])[0]
        q = (qs.get("q") or [""])[0].lower()
        with LOCK:
            d = load()
            if method == "GET" and path == "/api/v1/users/me":
                return self.send(200, user_out(find_user(d, d["serviceAccount"])))
            if method == "GET" and path == "/api/v1/meta/schemas/user/default":
                props = {k: {"title": k, "type": "string"} for k in d["users"][0]["profile"]}
                return self.send(200, {"id": f"{BASE}/meta/schemas/user/default", "name": "user",
                                       "definitions": {"base": {"properties": props}, "custom": {"properties": {}}}})
            if method == "GET" and path.startswith("/api/v1/meta/types/user"):
                return self.send(200, [{"id": "oty-default", "name": "user", "displayName": "User", "default": True}])
            if method == "GET" and path == "/api/v1/logs":
                return self.send(200, [])
            if method == "GET" and path == "/api/v1/users":
                items = [x for x in d["users"] if match_filter(x["profile"], x, flt)
                         and (not q or q in json.dumps(x["profile"]).lower())]
                chunk, nxt = self.page(items, qs, path)
                return self.send(200, [user_out(x) for x in chunk], nxt)
            m = re.fullmatch(r"/api/v1/users/([^/]+)", path)
            if m:
                usr = find_user(d, m.group(1))
                if method == "GET":
                    return self.send(200, user_out(usr)) if usr else self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                if method in ("POST", "PUT") and usr:
                    usr["profile"].update(self.body().get("profile", {}))
                    usr["lastUpdated"] = now()
                    save(d)
                    return self.send(200, user_out(usr))
                if method == "DELETE" and usr:
                    d["users"] = [x for x in d["users"] if x["id"] != usr["id"]]
                    d["memberships"] = [x for x in d["memberships"] if x[1] != usr["id"]]
                    save(d)
                    return self.send(204)
            m = re.fullmatch(r"/api/v1/users/([^/]+)/(groups|appLinks|roles|factors)", path)
            if method == "GET" and m:
                usr = find_user(d, m.group(1))
                if not usr:
                    return self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                if m.group(2) == "groups":
                    gids = [g for g, uid in d["memberships"] if uid == usr["id"]]
                    return self.send(200, [group_out(g) for g in d["groups"] if g["id"] in gids])
                if m.group(2) == "appLinks":
                    aids = [a for a, uid in d["appAssignments"] if uid == usr["id"]]
                    return self.send(200, [{"id": a["id"], "label": a["label"], "appName": a["name"], "appInstanceId": a["id"]}
                                           for a in d["apps"] if a["id"] in aids])
                return self.send(200, [])
            m = re.fullmatch(r"/api/v1/users/([^/]+)/lifecycle/(activate|deactivate|suspend|unsuspend|unlock|reactivate)", path)
            if method == "POST" and m:
                usr = find_user(d, m.group(1))
                if not usr:
                    return self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                usr["status"] = {"activate": "ACTIVE", "reactivate": "ACTIVE", "unsuspend": "ACTIVE", "unlock": "ACTIVE",
                                 "deactivate": "DEPROVISIONED", "suspend": "SUSPENDED"}[m.group(2)]
                usr["statusChanged"] = usr["lastUpdated"] = now()
                save(d)
                return self.send(200, {})
            if method == "POST" and path == "/api/v1/users":
                b = self.body()
                prof = b.get("profile", {})
                uid = "00u" + secrets.token_hex(7)
                t = now()
                usr = {"id": uid, "status": "ACTIVE", "created": t, "activated": t, "statusChanged": t, "lastLogin": None,
                       "lastUpdated": t, "passwordChanged": None, "profile": prof}
                d["users"].append(usr)
                for gid in b.get("groupIds", []):
                    d["memberships"].append([gid, uid])
                save(d)
                return self.send(200, user_out(usr))
            if method == "GET" and path == "/api/v1/groups":
                items = [g for g in d["groups"] if match_filter({"name": g["name"]}, g, flt)
                         and (not q or q in g["name"].lower())]
                chunk, nxt = self.page(items, qs, path)
                return self.send(200, [group_out(g) for g in chunk], nxt)
            m = re.fullmatch(r"/api/v1/groups/([^/]+)", path)
            if method == "GET" and m:
                g = next((x for x in d["groups"] if x["id"] == m.group(1)), None)
                return self.send(200, group_out(g)) if g else self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
            m = re.fullmatch(r"/api/v1/groups/([^/]+)/(users|apps)", path)
            if method == "GET" and m:
                gid = m.group(1)
                if m.group(2) == "users":
                    uids = [uid for g, uid in d["memberships"] if g == gid]
                    return self.send(200, [user_out(x) for x in d["users"] if x["id"] in uids])
                return self.send(200, [])
            m = re.fullmatch(r"/api/v1/groups/([^/]+)/users/([^/]+)", path)
            if m and method in ("PUT", "DELETE"):
                gid, uid = m.groups()
                usr = find_user(d, uid)
                if not usr or not any(g["id"] == gid for g in d["groups"]):
                    return self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                pair = [gid, usr["id"]]
                if method == "PUT" and pair not in d["memberships"]:
                    d["memberships"].append(pair)
                if method == "DELETE" and pair in d["memberships"]:
                    d["memberships"].remove(pair)
                save(d)
                return self.send(204)
            if method == "GET" and path == "/api/v1/apps":
                items = d["apps"]
                m2 = re.search(r'user\.id\s+eq\s+"([^"]+)"', flt or "")
                if m2:
                    aids = [a for a, uid in d["appAssignments"] if uid == m2.group(1)]
                    items = [a for a in items if a["id"] in aids]
                chunk, nxt = self.page(items, qs, path)
                return self.send(200, [app_out(a) for a in chunk], nxt)
            # Assign a user to an app (POST /apps/{id}/users) or remove the assignment (DELETE /apps/{id}/users/{uid}).
            m = re.fullmatch(r"/api/v1/apps/([^/]+)/users(?:/([^/]+))?", path)
            if m and (method == "POST" and not m.group(2) or method == "DELETE" and m.group(2)):
                usr = find_user(d, m.group(2) or self.body().get("id", ""))
                if not usr or not any(a["id"] == m.group(1) for a in d["apps"]):
                    return self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                pair = [m.group(1), usr["id"]]
                if method == "POST":
                    if pair not in d["appAssignments"]:
                        d["appAssignments"].append(pair)
                    save(d)
                    return self.send(200, {"id": usr["id"], "scope": "USER", "status": "ACTIVE"})
                if pair in d["appAssignments"]:
                    d["appAssignments"].remove(pair)
                save(d)
                return self.send(204)
            m = re.fullmatch(r"/api/v1/apps/([^/]+)(/users|/groups)?", path)
            if method == "GET" and m:
                a = next((x for x in d["apps"] if x["id"] == m.group(1)), None)
                if not a:
                    return self.send(404, {"errorCode": "E0000007", "errorSummary": "Not found"})
                if m.group(2) == "/users":
                    uids = [uid for aid, uid in d["appAssignments"] if aid == a["id"]]
                    return self.send(200, [{"id": uid, "scope": "USER"} for uid in uids])
                if m.group(2) == "/groups":
                    return self.send(200, [])
                return self.send(200, app_out(a))
        print("UNHANDLED", method, self.path, flush=True)
        return self.send(404, {"errorCode": "E0000022", "errorSummary": "The endpoint does not support the provided HTTP method"})

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")


if __name__ == "__main__":
    print("Okta lab mock on " + BASE)
    ThreadingHTTPServer(("127.0.0.1", 8097), H).serve_forever()
