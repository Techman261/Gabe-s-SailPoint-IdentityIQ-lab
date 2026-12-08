"""Headless test of SAML sign-in: IdentityIQ -> Keycloak login page -> SAMLResponse posted back to IdentityIQ.

Signs in as the Keycloak test user from ../keycloak/keycloak-lab.cfg (the password is never printed).
Usage: python -I test_saml_login.py
"""
import html
import http.cookiejar
import re
import urllib.parse
import urllib.request
from pathlib import Path

CFG = Path(__file__).resolve().parent.parent / "keycloak" / "keycloak-lab.cfg"
cfg = dict(l.split("=", 1) for l in CFG.read_text().splitlines() if "=" in l and not l.startswith("#"))
jar = http.cookiejar.CookieJar()
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def get(url, form=None):
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    with web.open(url, data) as r:
        out = r.geturl(), r.read().decode("utf-8", "replace")
    # Keycloak and Tomcat mark cookies Secure. Browsers still send those to localhost over http; Python does not.
    for c in jar:
        c.secure = False
    return out


def auto_post_form(page):
    """Return (action, fields) of an HTML form that posts SAML data."""
    action = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page, re.I).group(1))
    fields = {html.unescape(n): html.unescape(v) for n, v in
              re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"', page, re.I)}
    return action, fields


# 1. Open IdentityIQ: it should send the browser to Keycloak.
url, page = get("http://localhost:8080/identityiq/home.jsf")
if "SAMLRequest" in page and "<form" in page:
    action, fields = auto_post_form(page)
    url, page = get(action, fields)
print("1. after opening IdentityIQ:", url.split("?")[0])
if "127.0.0.1:8180" not in url:
    raise SystemExit("IdentityIQ did not send the browser to Keycloak")

# 2. Fill in the Keycloak login form.
login = html.unescape(re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', page, re.S).group(1))
url, page = get(login, {"username": cfg["testUser"], "password": cfg["testPassword"], "credentialId": ""})
if "SAMLResponse" not in page:
    err = re.search(r'id="input-error[^"]*"[^>]*>\s*([^<]+)', page)
    raise SystemExit("2. Keycloak did not return a SAML response" + (": " + err.group(1).strip() if err else ""))
print("2. Keycloak accepted the sign-in and returned a SAML response")

# 3. Post the SAML response to IdentityIQ's assertion consumer service.
action, fields = auto_post_form(page)
print("3. posting it to:", action)
url, page = get(action, fields)
print("4. landed on:", url.split("?")[0])
if "login.jsf" in url or "loginForm" in page:
    raise SystemExit("FAILED: IdentityIQ showed its login page again (see the SAML log)")
# After a new sign-in IdentityIQ first opens setTimeZone.jsf, then the home page.
print("SAML sign-in OK")
