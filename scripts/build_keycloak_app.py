"""Builds the "Lab Keycloak" Web Services application (Keycloak admin REST API, realm "lab") and its two tasks.

Auth: OAuth2 client credentials (client "sailpoint-iiq-connector"). Accounts match people by email.
Usage: python -I build_keycloak_app.py <output.xml> <keycloak-lab.cfg>
The output holds the client secret in plain text: delete it after importing.
"""
import re
import sys
import xml.dom.minidom as md
from pathlib import Path
from xml.sax.saxutils import escape

out = sys.argv[1]
cfg = dict(l.split("=", 1) for l in Path(sys.argv[2]).read_text().splitlines() if "=" in l and not l.startswith("#"))
secret = cfg["connectorClientSecret"]
APP = "Lab Keycloak"
KC = "http://127.0.0.1:8180"
PLAIN = ["id", "username", "email", "firstName", "lastName", "enabled"]
ACCT = {a: a for a in PLAIN}
GRP = {"id": "id", "name": "name", "path": "path"}


def q(s):
    return escape(s, {'"': "&quot;"})


def op(seq, name, optype, method, url, body="", root=None, mapping=None, parent=None, codes="2**"):
    m = f'''<Map>
<entry key="uniqueNameForEndPoint" value="{name}"/>
<entry key="operationType" value="{optype}"/>
<entry key="sequenceNumberForEndpoint" value="{seq}"/>
<entry key="httpMethodType" value="{method}"/>
<entry key="contextUrl" value="{q(url)}"/>
<entry key="header"><value><Map>
<entry key="Accept" value="application/json"/>
<entry key="Authorization" value="Bearer $application.accesstoken$"/>
<entry key="Content-Type" value="application/json"/>
</Map></value></entry>
<entry key="body"><value><Map>
<entry key="bodyFormat" value="raw"/>
<entry key="jsonBody" value="{q(body)}"/>
</Map></value></entry>
<entry key="responseCode"><value><List><String>{codes}</String></List></value></entry>
'''
    if parent:
        m += f'<entry key="parentEndpointName" value="{parent}"/>\n'
    if root:
        m += f'<entry key="rootPath" value="{root}"/>\n'
    if mapping:
        m += '<entry key="resMappingObj"><value><Map>\n'
        m += "".join(f'<entry key="{a}" value="{b}"/>\n' for a, b in mapping.items()) + "</Map></value></entry>\n"
    return m + "</Map>\n"


USER = "/users/$plan.nativeIdentity$"
MEMBER = USER + "/groups/$plan.groups$"
create = '{"username": "$plan.username$", "email": "$plan.email$", "firstName": "$plan.firstName$", "lastName": "$plan.lastName$", "enabled": true, "emailVerified": true}'
ops = (op(1, "Test Connection", "Test Connection", "GET", "/groups?max=1")
       + op(2, "Account Aggregation", "Account Aggregation", "GET", "/users?max=1000", "", "$", ACCT)
       + op(3, "Account Aggregation - Groups", "Account Aggregation", "GET", "/users/$response.id$/groups", "", "$",
            {"groups": "id"}, parent="Account Aggregation")
       + op(4, "Group Aggregation", "Group Aggregation", "GET", "/groups?max=1000", "", "$", GRP)
       + op(5, "Get Object", "Get Object", "GET", "/users/$getobject.nativeIdentity$", "", "$", ACCT)
       + op(6, "Get Object - Groups", "Get Object", "GET", "/users/$getobject.nativeIdentity$/groups", "", "$",
            {"groups": "id"}, parent="Get Object")
       + op(7, "Create Account", "Create Account", "POST", "/users", create)
       + op(8, "Create Account - Read Back", "Create Account", "GET", "/users?exact=true&username=$plan.username$", "", "$[0]", ACCT)
       + op(9, "Add Entitlement", "Add Entitlement", "PUT", MEMBER)
       + op(10, "Remove Entitlement", "Remove Entitlement", "DELETE", MEMBER)
       + op(11, "Disable Account", "Disable Account", "PUT", USER, '{"enabled": false}')
       + op(12, "Enable Account", "Enable Account", "PUT", USER, '{"enabled": true}')
       + op(13, "Delete Account", "Delete Account", "DELETE", USER))


def attr(n):
    return f'<AttributeDefinition name="{n}" type="string"/>\n'


def fld(name, label, script, req=False):
    r = ' required="true"' if req else ""
    return f'<Field displayName="{label}" name="{name}"{r} type="string"><Script><Source>{script}</Source></Script></Field>\n'


tasks = ""
for k in ("Group", "Account"):
    src = Path(__file__).parent.parent / "backup/iiq-export/TaskDefinition" / f"TaskDefinition-DevTrack-{k}-Aggregation.xml"
    t = src.read_text(encoding="utf-8")
    t = t[t.index("<TaskDefinition"):].replace("DevTrack", APP)
    tasks += re.sub(r'\s*<entry key="TaskDefinition\.run[^>]*/>', "", t) + "\n"

xml = f'''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="{APP} Correlation">
  <AttributeAssignments><Filter operation="EQ" property="email" value="email"/></AttributeAssignments>
</CorrelationConfig>
<Application connector="sailpoint.connector.webservices.WebServicesConnector" featuresString="PROVISIONING, ENABLE" icon="enterpriseIcon" name="{APP}" profileClass="" type="Web Services">
  <AccountCorrelationConfig><Reference class="sailpoint.object.CorrelationConfig" name="{APP} Correlation"/></AccountCorrelationConfig>
  <Attributes><Map>
<entry key="formPath" value="WebServicesAttributesForm.xhtml"/>
<entry key="encrypted" value="accesstoken,refresh_token,oauth_token_info,client_secret,private_key,private_key_password,clientCertificate,clientKeySpec,resourceOwnerPassword,custom_auth_token_info,password"/>
<entry key="version" value="v2"/>
<entry key="templateApplication" value="Web Services"/>
<entry key="authenticationMethod" value="OAuth2Login"/>
<entry key="grant_type" value="CLIENT_CREDENTIALS"/>
<entry key="token_url" value="{KC}/realms/lab/protocol/openid-connect/token"/>
<entry key="client_id" value="sailpoint-iiq-connector"/>
<entry key="client_secret" value="{q(secret)}"/>
<entry key="genericWebServiceBaseUrl" value="{KC}/admin/realms/lab"/>
<entry key="timeoutInSeconds" value="60"/>
<entry key="enableStatus" value="enabled=true"/>
<entry key="httpCookieSpecsStandard" value="true"/>
<entry key="enableHasMore"><value><Boolean>false</Boolean></value></entry>
<entry key="fixedPlanMultivaluedAttribute" value="true"/>
<entry key="connectionParameters"><value><List>
{ops}</List></value></entry>
<entry key="sysDescriptions"><value><Map>
<entry key="en_US" value="Keycloak 26 realm lab on this PC (localhost:8180), through the Keycloak admin REST API. The same Keycloak handles SAML sign-in to IdentityIQ."/>
</Map></value></entry>
  </Map></Attributes>
  <Owner><Reference class="sailpoint.object.Identity" name="spadmin"/></Owner>
  <ProvisioningForms>
    <Form name="Keycloak Create Account" objectType="account" type="Create">
      <Section name="Section 1">
{fld("username", "Username", 'return identity.getAttribute("hrUsername");', True)}{fld("email", "Email", "return identity.getEmail();", True)}{fld("firstName", "First Name", "return identity.getFirstname();")}{fld("lastName", "Last Name", "return identity.getLastname();")}      </Section>
    </Form>
  </ProvisioningForms>
  <Schemas>
    <Schema displayAttribute="username" groupAttribute="groups" identityAttribute="id" instanceAttribute="" nativeObjectType="user" objectType="account">
{"".join(attr(a) for a in PLAIN)}<AttributeDefinition entitlement="true" managed="true" multi="true" name="groups" schemaObjectType="group" type="string"/>
    </Schema>
    <Schema descriptionAttribute="path" displayAttribute="name" identityAttribute="id" instanceAttribute="" nativeObjectType="group" objectType="group">
{"".join(attr(a) for a in GRP)}    </Schema>
  </Schemas>
</Application>
{tasks}</sailpoint>
'''
md.parseString(xml.encode())
Path(out).write_text(xml, encoding="utf-8")
print("wrote", out)
