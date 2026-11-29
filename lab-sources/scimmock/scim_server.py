"""CloudWorks: lab SCIM 2.0 service provider (RFC 7643 / RFC 7644) for IdentityIQ's SCIM 2.0 connector.

Runs on http://127.0.0.1:8098/scim/v2 with OAuth-style bearer auth ("Authorization: Bearer <token>",
token in scim_server.cfg). Data in scim_data.json. CloudWorks is a fictional SaaS app.

Implements: ServiceProviderConfig, ResourceTypes, Schemas (core User, Enterprise User extension, Group),
Users and Groups with filter (eq / co / sw, and/or), startIndex/count paging, POST, GET, PUT, PATCH, DELETE.
Unknown paths are printed so missing calls are easy to spot.
"""
import configparser
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "scim_data.json")
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "scim_server.cfg"))
TOKEN = cfg.get("auth", "bearerToken", fallback="CHANGE_ME")
BASE = "http://127.0.0.1:8098/scim/v2"
LOCK = threading.Lock()
CORE_U = "urn:ietf:params:scim:schemas:core:2.0:User"
ENT_U = "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"
CORE_G = "urn:ietf:params:scim:schemas:core:2.0:Group"
LIST = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
PATCH = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
ERR = "urn:ietf:params:scim:api:messages:2.0:Error"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, DATA)


def attr(name, typ="string", multi=False, sub=None, req=False, uniq="none", mut="readWrite", ret="default"):
    a = {"name": name, "type": typ, "multiValued": multi, "description": name, "required": req, "caseExact": False,
         "mutability": mut, "returned": ret, "uniqueness": uniq}
    if sub:
        a["subAttributes"] = sub
    return a


def schemas():
    multi_sub = [attr("value"), attr("type"), attr("primary", "boolean")]
    user = {"id": CORE_U, "name": "User", "description": "User Account", "attributes": [
        attr("userName", req=True, uniq="server"),
        attr("name", "complex", sub=[attr("formatted"), attr("familyName"), attr("givenName")]),
        attr("displayName"), attr("title"), attr("userType"), attr("active", "boolean"),
        attr("emails", "complex", True, multi_sub), attr("phoneNumbers", "complex", True, multi_sub),
        attr("groups", "complex", True, [attr("value", mut="readOnly"), attr("display", mut="readOnly")], mut="readOnly")],
        "meta": {"resourceType": "Schema", "location": f"{BASE}/Schemas/{CORE_U}"}}
    ent = {"id": ENT_U, "name": "EnterpriseUser", "description": "Enterprise User", "attributes": [
        attr("employeeNumber"), attr("costCenter"), attr("organization"), attr("division"), attr("department"),
        attr("manager", "complex", sub=[attr("value"), attr("displayName", mut="readOnly")])],
        "meta": {"resourceType": "Schema", "location": f"{BASE}/Schemas/{ENT_U}"}}
    grp = {"id": CORE_G, "name": "Group", "description": "Group", "attributes": [
        attr("displayName", req=True),
        attr("members", "complex", True, [attr("value", mut="immutable"), attr("display", mut="readOnly"), attr("type", mut="immutable")])],
        "meta": {"resourceType": "Schema", "location": f"{BASE}/Schemas/{CORE_G}"}}
    return [user, ent, grp]


def user_out(d, u):
    o = {"schemas": [CORE_U, ENT_U], "id": u["id"], "userName": u["userName"], "name": u["name"],
         "displayName": u["displayName"], "title": u.get("title", ""), "userType": u.get("userType", "Employee"),
         "active": u["active"], "emails": u.get("emails", []), "phoneNumbers": u.get("phoneNumbers", []),
         "groups": [{"value": g["id"], "display": g["displayName"], "$ref": f"{BASE}/Groups/{g['id']}"}
                    for g in d["groups"] if any(m["value"] == u["id"] for m in g["members"])],
         ENT_U: u.get(ENT_U, {}),
         "meta": {"resourceType": "User", "created": u["created"], "lastModified": u["lastModified"],
                  "location": f"{BASE}/Users/{u['id']}", "version": 'W/"%s"' % u["lastModified"]}}
    return o


def group_out(d, g):
    names = {u["id"]: u["displayName"] for u in d["users"]}
    return {"schemas": [CORE_G], "id": g["id"], "displayName": g["displayName"],
            "members": [{"value": m["value"], "display": names.get(m["value"], ""), "type": "User",
                         "$ref": f"{BASE}/Users/{m['value']}"} for m in g["members"]],
            "meta": {"resourceType": "Group", "created": g["created"], "lastModified": g["lastModified"],
                     "location": f"{BASE}/Groups/{g['id']}"}}


def get_path(obj, path):
    """Resolve a SCIM attribute path like 'userName', 'name.givenName', 'emails.value', 'urn:...:User:employeeNumber'."""
    if path.startswith(ENT_U + ":"):
        obj, path = obj.get(ENT_U, {}), path[len(ENT_U) + 1:]
    cur = [obj]
    for part in path.split("."):
        nxt = []
        for c in cur:
            v = c.get(part) if isinstance(c, dict) else None
            if v is None:
                for k in (c or {}):
                    if isinstance(c, dict) and k.lower() == part.lower():
                        v = c[k]
            if isinstance(v, list):
                nxt.extend(v)
            elif v is not None:
                nxt.append(v)
        cur = nxt
    return cur


def matches(obj, flt):
    if not flt:
        return True
    for clause in re.split(r"\s+or\s+", flt, flags=re.I):
        ok = True
        for part in re.split(r"\s+and\s+", clause, flags=re.I):
            m = re.match(r'\(?\s*([\w.:\-]+)\s+(eq|co|sw|ne|pr)\s*(?:"([^"]*)"|(\S+))?\s*\)?', part.strip(), re.I)
            if not m:
                continue
            path, op, sval, bval = m.groups()
            want = sval if sval is not None else bval
            vals = [str(v).lower() for v in get_path(obj, path) if not isinstance(v, (dict, list))]
            w = (want or "").lower()
            op = op.lower()
            hit = (op == "pr" and bool(vals)) or (op == "eq" and w in vals) or (op == "ne" and w not in vals) \
                or (op == "co" and any(w in v for v in vals)) or (op == "sw" and any(v.startswith(w) for v in vals))
            ok = ok and hit
        if ok:
            return True
    return False


class H(BaseHTTPRequestHandler):
    server_version = "CloudWorksSCIM/1.0"

    def log_message(self, fmt, *args):
        print("%s %s" % (self.log_date_time_string(), fmt % args), flush=True)

    def send(self, code, body=None):
        b = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/scim+json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        if b:
            self.wfile.write(b)

    def err(self, code, detail, scim_type=None):
        e = {"schemas": [ERR], "status": str(code), "detail": detail}
        if scim_type:
            e["scimType"] = scim_type
        return self.send(code, e)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return {}

    def listing(self, items, qs):
        start = max(1, int((qs.get("startIndex") or ["1"])[0]))
        count = int((qs.get("count") or ["100"])[0])
        page = items[start - 1:start - 1 + count]
        return {"schemas": [LIST], "totalResults": len(items), "startIndex": start, "itemsPerPage": len(page), "Resources": page}

    def route(self, method):
        u = urlparse(self.path)
        path = u.path.rstrip("/")
        qs = parse_qs(u.query)
        if not path.startswith("/scim/v2"):
            print("UNHANDLED", method, self.path, flush=True)
            return self.err(404, "not found")
        path = path[len("/scim/v2"):] or "/"
        if path not in ("/ServiceProviderConfig",) and self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.err(401, "Authorization failure. The authorization header is invalid or missing.")
        flt = unquote((qs.get("filter") or [""])[0])
        with LOCK:
            d = load()
            if method == "GET" and path == "/ServiceProviderConfig":
                return self.send(200, {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
                                       "patch": {"supported": True}, "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
                                       "filter": {"supported": True, "maxResults": 200}, "changePassword": {"supported": False},
                                       "sort": {"supported": False}, "etag": {"supported": False},
                                       "authenticationSchemes": [{"type": "oauthbearertoken", "name": "OAuth Bearer Token",
                                                                  "description": "Authentication using an OAuth bearer token", "primary": True}],
                                       "meta": {"resourceType": "ServiceProviderConfig", "location": f"{BASE}/ServiceProviderConfig"}})
            if method == "GET" and path == "/ResourceTypes":
                rts = [{"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"], "id": "User", "name": "User",
                        "endpoint": "/Users", "schema": CORE_U, "schemaExtensions": [{"schema": ENT_U, "required": False}],
                        "meta": {"resourceType": "ResourceType", "location": f"{BASE}/ResourceTypes/User"}},
                       {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"], "id": "Group", "name": "Group",
                        "endpoint": "/Groups", "schema": CORE_G,
                        "meta": {"resourceType": "ResourceType", "location": f"{BASE}/ResourceTypes/Group"}}]
                return self.send(200, self.listing(rts, qs))
            if method == "GET" and path == "/Schemas":
                return self.send(200, self.listing(schemas(), qs))
            m = re.fullmatch(r"/Schemas/(.+)", path)
            if method == "GET" and m:
                s = next((x for x in schemas() if x["id"] == unquote(m.group(1))), None)
                return self.send(200, s) if s else self.err(404, "schema not found")
            if method == "GET" and path in ("/Entitlements", "/Roles"):
                return self.send(200, self.listing([], qs))

            # ---- Users
            if method == "GET" and path == "/Users":
                items = [user_out(d, x) for x in d["users"]]
                return self.send(200, self.listing([x for x in items if matches(x, flt)], qs))
            if method == "POST" and path == "/Users":
                b = self.body()
                if any(x["userName"].lower() == str(b.get("userName", "")).lower() for x in d["users"]):
                    return self.err(409, "userName already exists", "uniqueness")
                t = now()
                usr = {"id": str(uuid.uuid4()), "userName": b.get("userName"), "name": b.get("name", {}),
                       "displayName": b.get("displayName", ""), "title": b.get("title", ""), "userType": b.get("userType", "Employee"),
                       "active": b.get("active", True), "emails": b.get("emails", []), "phoneNumbers": b.get("phoneNumbers", []),
                       ENT_U: b.get(ENT_U, {}), "created": t, "lastModified": t}
                d["users"].append(usr)
                save(d)
                return self.send(201, user_out(d, usr))
            m = re.fullmatch(r"/Users/([^/]+)", path)
            if m:
                usr = next((x for x in d["users"] if x["id"] == m.group(1)), None)
                if not usr:
                    return self.err(404, "Resource %s not found" % m.group(1))
                if method == "GET":
                    return self.send(200, user_out(d, usr))
                if method == "DELETE":
                    d["users"].remove(usr)
                    for g in d["groups"]:
                        g["members"] = [x for x in g["members"] if x["value"] != usr["id"]]
                    save(d)
                    return self.send(204)
                if method == "PUT":
                    b = self.body()
                    for k in ("userName", "name", "displayName", "title", "userType", "active", "emails", "phoneNumbers", ENT_U):
                        if k in b:
                            usr[k] = b[k]
                    usr["lastModified"] = now()
                    save(d)
                    return self.send(200, user_out(d, usr))
                if method == "PATCH":
                    for op in self.body().get("Operations", []):
                        o, p, v = op.get("op", "").lower(), op.get("path"), op.get("value")
                        if p is None and isinstance(v, dict):
                            for k, val in v.items():
                                if k == ENT_U:
                                    usr.setdefault(ENT_U, {}).update(val)
                                elif k.startswith(ENT_U + ":"):
                                    usr.setdefault(ENT_U, {})[k[len(ENT_U) + 1:]] = val
                                else:
                                    usr[k] = val
                        elif p:
                            if p.startswith(ENT_U + ":"):
                                usr.setdefault(ENT_U, {})[p[len(ENT_U) + 1:]] = None if o == "remove" else v
                            elif "." in p and not p.startswith("emails") and not p.startswith("phoneNumbers"):
                                top, sub = p.split(".", 1)
                                usr.setdefault(top, {})[sub] = None if o == "remove" else v
                            else:
                                usr[p.split("[")[0]] = None if o == "remove" else v
                    usr["lastModified"] = now()
                    save(d)
                    return self.send(200, user_out(d, usr))

            # ---- Groups
            if method == "GET" and path == "/Groups":
                items = [group_out(d, g) for g in d["groups"]]
                return self.send(200, self.listing([x for x in items if matches(x, flt)], qs))
            if method == "POST" and path == "/Groups":
                b = self.body()
                t = now()
                g = {"id": str(uuid.uuid4()), "displayName": b.get("displayName"), "members": [{"value": x["value"]} for x in b.get("members", [])],
                     "created": t, "lastModified": t}
                d["groups"].append(g)
                save(d)
                return self.send(201, group_out(d, g))
            m = re.fullmatch(r"/Groups/([^/]+)", path)
            if m:
                g = next((x for x in d["groups"] if x["id"] == m.group(1)), None)
                if not g:
                    return self.err(404, "Resource %s not found" % m.group(1))
                if method == "GET":
                    return self.send(200, group_out(d, g))
                if method == "DELETE":
                    d["groups"].remove(g)
                    save(d)
                    return self.send(204)
                if method == "PUT":
                    b = self.body()
                    g["displayName"] = b.get("displayName", g["displayName"])
                    if "members" in b:
                        g["members"] = [{"value": x["value"]} for x in b["members"]]
                    g["lastModified"] = now()
                    save(d)
                    return self.send(200, group_out(d, g))
                if method == "PATCH":
                    for op in self.body().get("Operations", []):
                        o, p, v = op.get("op", "").lower(), op.get("path") or "", op.get("value")
                        if p == "members" or (not p and isinstance(v, dict) and "members" in v):
                            vals = v["members"] if isinstance(v, dict) else (v or [])
                            ids = [x["value"] for x in vals]
                            if o == "add":
                                g["members"] += [{"value": i} for i in ids if all(x["value"] != i for x in g["members"])]
                            elif o == "remove":
                                g["members"] = [x for x in g["members"] if x["value"] not in ids] if ids else []
                            elif o == "replace":
                                g["members"] = [{"value": i} for i in ids]
                        mm = re.fullmatch(r'members\[value eq "([^"]+)"\]', p)
                        if mm and o == "remove":
                            g["members"] = [x for x in g["members"] if x["value"] != mm.group(1)]
                        if p == "displayName" and o in ("add", "replace"):
                            g["displayName"] = v
                    g["lastModified"] = now()
                    save(d)
                    return self.send(200, group_out(d, g))
        print("UNHANDLED", method, self.path, flush=True)
        return self.err(404, "not found")

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_PATCH(self):
        self.route("PATCH")

    def do_DELETE(self):
        self.route("DELETE")


if __name__ == "__main__":
    print("CloudWorks SCIM 2.0 service provider on " + BASE)
    ThreadingHTTPServer(("127.0.0.1", 8098), H).serve_forever()
