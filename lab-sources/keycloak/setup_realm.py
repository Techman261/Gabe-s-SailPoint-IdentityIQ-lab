"""Creates the "lab" realm in the local Keycloak (http://127.0.0.1:8180) for the IdentityIQ lab.

- users copied from the HR file (username = HR username, email, names; inactive in HR = disabled)
- groups, a few memberships, and one orphan account (temp.contractor) with no HR record
- client "sailpoint-iiq-connector": service account IdentityIQ uses to read and manage users and groups
- client "identityiq": SAML client for IdentityIQ sign-in (assertions to http://localhost:8080/identityiq/home.jsf)
- a random test password for gitegbe, so SAML sign-in can be tested

Writes generated secrets to ../keycloak/keycloak-lab.cfg (never printed). Safe to run again.
Usage: python -I setup_realm.py
"""
import csv
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8180"
REALM = "lab"
SP = Path(__file__).resolve().parent.parent
CFG = SP / "keycloak" / "keycloak-lab.cfg"
cfg = dict(l.split("=", 1) for l in CFG.read_text().splitlines() if "=" in l and not l.startswith("#"))


def save_cfg(key, value):
    cfg[key] = value
    lines = [l for l in CFG.read_text().splitlines() if not l.startswith(key + "=")]
    CFG.write_text("\n".join(lines + [f"{key}={value}"]) + "\n")


def call(method, path, body=None, token=None, form=None, ok404=False):
    data, headers = None, {}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return json.loads(raw) if raw and r.headers.get_content_type() == "application/json" else raw.decode()
    except urllib.error.HTTPError as e:
        if ok404 and e.code == 404:
            return None
        raise SystemExit(f"{method} {path} -> {e.code} {e.read()[:300]!r}")


tok = call("POST", "/realms/master/protocol/openid-connect/token",
           form={"grant_type": "password", "client_id": "admin-cli",
                 "username": cfg["adminUser"], "password": cfg["adminPassword"]})["access_token"]
A = f"/admin/realms/{REALM}"

if call("GET", A, token=tok, ok404=True) is None:
    call("POST", "/admin/realms", {"realm": REALM, "enabled": True, "displayName": "IdentityIQ Lab"}, tok)
    print("realm created")

# Groups
want_groups = ["IIQ Users", "Engineering", "Finance Apps", "Keycloak Admins"]
have = {g["name"]: g["id"] for g in call("GET", A + "/groups", token=tok)}
for g in want_groups:
    if g not in have:
        call("POST", A + "/groups", {"name": g}, tok)
groups = {g["name"]: g["id"] for g in call("GET", A + "/groups", token=tok)}

# Users from HR
rows = list(csv.DictReader(open(SP / "connectors" / "HR_Employees.csv", encoding="utf-8-sig")))
pick = [r for r in rows if r["department"] in ("IT", "Finance") or r["username"] == "gitegbe"]
people = [dict(username=r["username"], email=r["email"], firstName=r["firstName"], lastName=r["lastName"],
               enabled=r["status"] == "Active", dept=r["department"]) for r in pick]
people.append(dict(username="temp.contractor", email="temp.contractor@partner.example.com", firstName="Temp",
                   lastName="Contractor", enabled=True, dept="none"))
for p in people:
    found = call("GET", A + "/users?exact=true&username=" + urllib.parse.quote(p["username"]), token=tok)
    if not found:
        call("POST", A + "/users", {k: p[k] for k in ("username", "email", "firstName", "lastName", "enabled")}
             | {"emailVerified": True}, tok)
        uid = call("GET", A + "/users?exact=true&username=" + urllib.parse.quote(p["username"]), token=tok)[0]["id"]
        member = ["IIQ Users"] + (["Engineering"] if p["dept"] == "IT" else []) + (["Finance Apps"] if p["dept"] == "Finance" else []) \
            + (["Keycloak Admins"] if p["username"] in ("gitegbe", "temp.contractor") else [])
        for g in member:
            call("PUT", f"{A}/users/{uid}/groups/{groups[g]}", token=tok)
print("users in realm:", len(call("GET", A + "/users?max=500", token=tok)))

# Test password for SAML sign-in (gitegbe)
if "testPassword" not in cfg:
    save_cfg("testUser", "gitegbe")
    save_cfg("testPassword", secrets.token_urlsafe(18))
uid = call("GET", A + "/users?exact=true&username=gitegbe", token=tok)[0]["id"]
call("PUT", f"{A}/users/{uid}/reset-password", {"type": "password", "value": cfg["testPassword"], "temporary": False}, tok)

# Client 1: connector service account
def client(client_id):
    c = call("GET", A + "/clients?clientId=" + urllib.parse.quote(client_id), token=tok)
    return c[0] if c else None

if not client("sailpoint-iiq-connector"):
    call("POST", A + "/clients", {"clientId": "sailpoint-iiq-connector", "name": "SailPoint IdentityIQ connector",
                                  "protocol": "openid-connect", "publicClient": False,
                                  "serviceAccountsEnabled": True, "standardFlowEnabled": False,
                                  "directAccessGrantsEnabled": False, "clientAuthenticatorType": "client-secret"}, tok)
c1 = client("sailpoint-iiq-connector")
save_cfg("connectorClientSecret", call("GET", f"{A}/clients/{c1['id']}/client-secret", token=tok)["value"])
sa = call("GET", f"{A}/clients/{c1['id']}/service-account-user", token=tok)
rm = client("realm-management")
roles = [r for r in call("GET", f"{A}/clients/{rm['id']}/roles", token=tok) if r["name"] in ("view-users", "manage-users", "query-groups", "query-users")]
call("POST", f"{A}/users/{sa['id']}/role-mappings/clients/{rm['id']}", roles, tok)
# Keycloak 26.6+ checks that admin API tokens carry the admin API audience: the kc-admin-api scope adds it.
c1["attributes"] = c1.get("attributes", {}) | {"client_credentials.use_refresh_token": "false"}
call("PUT", f"{A}/clients/{c1['id']}", c1, tok)
api_scope = [s for s in call("GET", A + "/client-scopes", token=tok) if s["name"] == "kc-admin-api"]
if api_scope:
    call("PUT", f"{A}/clients/{c1['id']}/default-client-scopes/{api_scope[0]['id']}", token=tok)

# Client 2: SAML sign-in for IdentityIQ
saml_attrs = {
    "saml.client.signature": "false",          # IdentityIQ does not sign its AuthnRequest
    "saml.server.signature": "true",           # sign the Response
    "saml.assertion.signature": "true",        # and the Assertion
    "saml.signature.algorithm": "RSA_SHA256",
    "saml_force_name_id_format": "true",
    "saml_name_id_format": "email",
    "saml.authnstatement": "true",
    "saml_assertion_consumer_url_post": "http://localhost:8080/identityiq/home.jsf",
}
body = {"clientId": "identityiq", "name": "SailPoint IdentityIQ (SAML sign-in)", "protocol": "saml", "enabled": True,
        "redirectUris": ["http://localhost:8080/identityiq/*"], "baseUrl": "http://localhost:8080/identityiq/",
        "frontchannelLogout": True, "attributes": saml_attrs}
c2 = client("identityiq")
if c2:
    call("PUT", f"{A}/clients/{c2['id']}", c2 | body | {"attributes": c2.get("attributes", {}) | saml_attrs}, tok)
else:
    call("POST", A + "/clients", body, tok)

desc = call("GET", f"/realms/{REALM}/protocol/saml/descriptor")
print("SAML descriptor bytes:", len(desc))
print("done")
