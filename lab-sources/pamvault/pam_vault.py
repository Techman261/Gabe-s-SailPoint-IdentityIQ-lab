"""VaultLab: lab Privileged Access Management vault exposing SCIM 2.0 with the PAM extensions used by
IdentityIQ's "Privileged Account Management" application type (the model CyberArk's SCIM server uses).

Runs on http://127.0.0.1:8099/scim/v2 with an OAuth-style bearer token (pam_vault.cfg). Data in pam_data.json.
VaultLab is fictional; it stores no real secrets (privileged data has metadata only, never passwords).

Resource types:  User  Group  Container (safe)  PrivilegedData (vaulted account)
                 ContainerPermission (who may use a safe, with rights)  PrivilegedDataPermission
Supports: discovery endpoints, list with filter (eq/co/sw, and/or) and startIndex/count, GET/POST/PUT/PATCH/DELETE.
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
DATA = os.path.join(HERE, "pam_data.json")
cfg = configparser.ConfigParser()
cfg.read(os.path.join(HERE, "pam_vault.cfg"))
TOKEN = cfg.get("auth", "bearerToken", fallback="CHANGE_ME")
BASE = "http://127.0.0.1:8099/scim/v2"
LOCK = threading.Lock()
LIST = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
ERR = "urn:ietf:params:scim:api:messages:2.0:Error"
PAM = "urn:ietf:params:scim:schemas:pam:1.0:"
RT = {  # resource type name -> (endpoint, schema urn, data key)
    "User": ("/Users", "urn:ietf:params:scim:schemas:core:2.0:User", "users"),
    "Group": ("/Groups", "urn:ietf:params:scim:schemas:core:2.0:Group", "groups"),
    "Container": ("/Containers", PAM + "Container", "containers"),
    "PrivilegedData": ("/PrivilegedData", PAM + "PrivilegedData", "privilegedData"),
    "ContainerPermission": ("/ContainerPermissions", PAM + "ContainerPermission", "containerPermissions"),
    "PrivilegedDataPermission": ("/PrivilegedDataPermissions", PAM + "PrivilegedDataPermission", "privilegedDataPermissions"),
}
BY_ENDPOINT = {v[0]: k for k, v in RT.items()}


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


def a(name, typ="string", multi=False, sub=None, req=False, mut="readWrite"):
    r = {"name": name, "type": typ, "multiValued": multi, "description": name, "required": req,
         "caseExact": False, "mutability": mut, "returned": "default", "uniqueness": "none"}
    if sub:
        r["subAttributes"] = sub
    return r


REF = [a("value"), a("$ref", "reference"), a("display")]
SCHEMAS = [
    {"id": RT["User"][1], "name": "User", "attributes": [
        a("userName", req=True), a("name", "complex", sub=[a("formatted"), a("familyName"), a("givenName")]),
        a("displayName"), a("title"), a("userType"), a("active", "boolean"),
        a("emails", "complex", True, [a("value"), a("display"), a("type"), a("primary", "boolean")]),
        a("groups", "complex", True, REF + [a("type")], mut="readOnly")]},
    {"id": PAM + "LinkedObject", "name": "LinkedObject", "attributes": [a("source"), a("nativeIdentifier")]},
    {"id": RT["Group"][1], "name": "Group", "attributes": [a("displayName", req=True), a("members", "complex", True, REF + [a("type")])]},
    {"id": RT["Container"][1], "name": "Container", "attributes": [
        a("name", req=True), a("displayName"), a("description"), a("type"),
        a("owner", "complex", sub=REF), a("privilegedData", "complex", True, REF + [a("type")], mut="readOnly")]},
    {"id": RT["PrivilegedData"][1], "name": "PrivilegedData", "attributes": [
        a("name", req=True), a("description"), a("type"), a("container", "complex", sub=REF)]},
    {"id": RT["ContainerPermission"][1], "name": "ContainerPermission", "attributes": [
        a("container", "complex", sub=REF), a("user", "complex", sub=REF), a("group", "complex", sub=REF), a("rights", multi=True)]},
    {"id": RT["PrivilegedDataPermission"][1], "name": "PrivilegedDataPermission", "attributes": [
        a("privilegedData", "complex", sub=REF), a("user", "complex", sub=REF), a("group", "complex", sub=REF), a("rights", multi=True)]},
]
for s in SCHEMAS:
    s["description"] = s["name"]
    s["meta"] = {"resourceType": "Schema", "location": f"{BASE}/Schemas/{s['id']}"}


def ref(kind, obj_id, display):
    return {"value": obj_id, "$ref": f"{BASE}{RT[kind][0]}/{obj_id}", "display": display}


def render(d, kind, o):
    names = {k: {x["id"]: x.get("displayName") or x.get("name") or x.get("userName") for x in d[RT[k][2]]}
             for k in ("User", "Group", "Container", "PrivilegedData")}
    out = {"schemas": [RT[kind][1]], "id": o["id"]}
    if kind == "User":
        out["schemas"].append(PAM + "LinkedObject")
        out.update({k: o.get(k) for k in ("userName", "name", "displayName", "title", "userType", "active", "emails")})
        out["groups"] = [dict(ref("Group", g["id"], g["displayName"]), type="direct") for g in d["groups"] if o["id"] in g["members"]]
        out[PAM + "LinkedObject"] = {"source": o.get("source", ""), "nativeIdentifier": o.get("nativeIdentifier", "")}
    elif kind == "Group":
        out["displayName"] = o["displayName"]
        out["members"] = [dict(ref("User", m, names["User"].get(m, "")), type="User") for m in o["members"]]
    elif kind == "Container":
        out.update({k: o.get(k) for k in ("name", "displayName", "description", "type")})
        if o.get("owner"):
            out["owner"] = ref("User", o["owner"], names["User"].get(o["owner"], ""))
        out["privilegedData"] = [dict(ref("PrivilegedData", p["id"], p["name"]), type=p["type"])
                                 for p in d["privilegedData"] if p["container"] == o["id"]]
    elif kind == "PrivilegedData":
        out.update({k: o.get(k) for k in ("name", "description", "type")})
        out["container"] = ref("Container", o["container"], names["Container"].get(o["container"], ""))
    else:  # permissions
        tgt = "Container" if kind == "ContainerPermission" else "PrivilegedData"
        key = "container" if tgt == "Container" else "privilegedData"
        out[key] = ref(tgt, o[key], names[tgt].get(o[key], ""))
        if o.get("user"):
            out["user"] = ref("User", o["user"], names["User"].get(o["user"], ""))
        if o.get("group"):
            out["group"] = ref("Group", o["group"], names["Group"].get(o["group"], ""))
        out["rights"] = o.get("rights", [])
    out["meta"] = {"resourceType": kind, "created": o.get("created", now()), "lastModified": o.get("lastModified", now()),
                   "location": f"{BASE}{RT[kind][0]}/{o['id']}"}
    return out


def values(obj, path):
    cur = [obj]
    for part in path.split("."):
        nxt = []
        for c in cur:
            if isinstance(c, dict):
                v = next((c[k] for k in c if k.lower() == part.lower()), None)
                if isinstance(v, list):
                    nxt.extend(v)
                elif v is not None:
                    nxt.append(v)
        cur = nxt
    return [str(v).lower() for v in cur if not isinstance(v, (dict, list))]


def matches(obj, flt):
    if not flt:
        return True
    for clause in re.split(r"\s+or\s+", flt, flags=re.I):
        ok = True
        for part in re.split(r"\s+and\s+", clause, flags=re.I):
            m = re.match(r'\(?\s*([\w.$:\-]+)\s+(eq|co|sw|pr)\s*(?:"([^"]*)")?\s*\)?', part.strip(), re.I)
            if not m:
                continue
            path, op, want = m.group(1), m.group(2).lower(), (m.group(3) or "").lower()
            if path.startswith(PAM):
                path = path.split(":")[-1]
            vals = values(obj, path)
            ok = ok and ((op == "pr" and bool(vals)) or (op == "eq" and want in vals)
                         or (op == "co" and any(want in v for v in vals)) or (op == "sw" and any(v.startswith(want) for v in vals)))
        if ok:
            return True
    return False


def ingest(kind, body, existing=None):
    """Store a resource from a SCIM body (create or replace)."""
    o = dict(existing or {})
    if kind == "User":
        for k in ("userName", "name", "displayName", "title", "userType", "active", "emails"):
            if k in body:
                o[k] = body[k]
        lo = body.get(PAM + "LinkedObject", {})
        o["source"], o["nativeIdentifier"] = lo.get("source", o.get("source", "")), lo.get("nativeIdentifier", o.get("nativeIdentifier", ""))
    elif kind == "Group":
        o["displayName"] = body.get("displayName", o.get("displayName"))
        if "members" in body:
            o["members"] = [m["value"] for m in body["members"]]
        o.setdefault("members", [])
    elif kind == "Container":
        for k in ("name", "displayName", "description", "type"):
            if k in body:
                o[k] = body[k]
        if body.get("owner"):
            o["owner"] = body["owner"].get("value")
    elif kind == "PrivilegedData":
        for k in ("name", "description", "type"):
            if k in body:
                o[k] = body[k]
        if body.get("container"):
            o["container"] = body["container"].get("value")
    else:
        key = "container" if kind == "ContainerPermission" else "privilegedData"
        if body.get(key):
            o[key] = body[key].get("value")
        for k in ("user", "group"):
            if body.get(k):
                o[k] = body[k].get("value")
        if "rights" in body:
            o["rights"] = body["rights"]
    t = now()
    o.setdefault("id", str(uuid.uuid4()))
    o.setdefault("created", t)
    o["lastModified"] = t
    return o


class H(BaseHTTPRequestHandler):
    server_version = "VaultLabSCIM/1.0"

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

    def err(self, code, detail):
        return self.send(code, {"schemas": [ERR], "status": str(code), "detail": detail})

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return {}

    def listing(self, items, qs):
        start = max(1, int((qs.get("startIndex") or ["1"])[0]))
        count = int((qs.get("count") or ["1000"])[0])
        page = items[start - 1:start - 1 + count]
        return {"schemas": [LIST], "totalResults": len(items), "startIndex": start, "itemsPerPage": len(page), "Resources": page}

    def route(self, method):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        path = u.path.rstrip("/")
        if not path.startswith("/scim/v2"):
            print("UNHANDLED", method, self.path, flush=True)
            return self.err(404, "not found")
        path = path[len("/scim/v2"):] or "/"
        if path != "/ServiceProviderConfig" and self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.err(401, "Authorization failure")
        flt = unquote((qs.get("filter") or [""])[0])
        with LOCK:
            d = load()
            if method == "GET" and path == "/ServiceProviderConfig":
                return self.send(200, {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
                                       "patch": {"supported": True}, "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
                                       "filter": {"supported": True, "maxResults": 1000}, "changePassword": {"supported": False},
                                       "sort": {"supported": False}, "etag": {"supported": False},
                                       "authenticationSchemes": [{"type": "oauthbearertoken", "name": "OAuth Bearer Token",
                                                                  "description": "Bearer token", "primary": True}]})
            if method == "GET" and path == "/ResourceTypes":
                rts = [{"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"], "id": k, "name": k, "endpoint": v[0],
                        "schema": v[1], **({"schemaExtensions": [{"schema": PAM + "LinkedObject", "required": False}]} if k == "User" else {}),
                        "meta": {"resourceType": "ResourceType", "location": f"{BASE}/ResourceTypes/{k}"}} for k, v in RT.items()]
                return self.send(200, self.listing(rts, qs))
            if method == "GET" and path == "/Schemas":
                return self.send(200, self.listing(SCHEMAS, qs))
            m = re.fullmatch(r"/Schemas/(.+)", path)
            if method == "GET" and m:
                s = next((x for x in SCHEMAS if x["id"] == unquote(m.group(1))), None)
                return self.send(200, s) if s else self.err(404, "schema not found")
            m = re.fullmatch(r"(/[A-Za-z]+)(?:/([^/]+))?", path)
            if m and m.group(1) in BY_ENDPOINT:
                kind = BY_ENDPOINT[m.group(1)]
                coll = d[RT[kind][2]]
                rid = m.group(2)
                if rid is None and method == "GET":
                    items = [render(d, kind, o) for o in coll]
                    return self.send(200, self.listing([x for x in items if matches(x, flt)], qs))
                if rid is None and method == "POST":
                    o = ingest(kind, self.body())
                    coll.append(o)
                    save(d)
                    return self.send(201, render(d, kind, o))
                o = next((x for x in coll if x["id"] == rid), None)
                if not o:
                    return self.err(404, "Resource %s not found" % rid)
                if method == "GET":
                    return self.send(200, render(d, kind, o))
                if method == "DELETE":
                    coll.remove(o)
                    save(d)
                    return self.send(204)
                if method == "PUT":
                    coll[coll.index(o)] = o2 = ingest(kind, self.body(), o)
                    save(d)
                    return self.send(200, render(d, kind, o2))
                if method == "PATCH":
                    for op in self.body().get("Operations", []):
                        verb, p, v = op.get("op", "").lower(), op.get("path") or "", op.get("value")
                        if kind == "Group" and (p == "members" or (not p and isinstance(v, dict) and "members" in v)):
                            ids = [x["value"] for x in (v["members"] if isinstance(v, dict) else v or [])]
                            if verb == "add":
                                o["members"] += [i for i in ids if i not in o["members"]]
                            elif verb == "remove":
                                o["members"] = [x for x in o["members"] if x not in ids] if ids else []
                            elif verb == "replace":
                                o["members"] = ids
                        elif p == "rights":
                            o["rights"] = [] if verb == "remove" else (v if isinstance(v, list) else [v])
                        elif p:
                            o[p] = None if verb == "remove" else v
                        elif isinstance(v, dict):
                            o.update(ingest(kind, v, o))
                    o["lastModified"] = now()
                    save(d)
                    return self.send(200, render(d, kind, o))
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
    print("VaultLab PAM SCIM service on " + BASE)
    ThreadingHTTPServer(("127.0.0.1", 8099), H).serve_forever()
