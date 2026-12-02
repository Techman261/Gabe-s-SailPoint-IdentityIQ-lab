"""Builds the "Lab SolarWinds Service Desk" Web Services application (practice API on port 8100) and its two tasks.

Usage: python -I build_servicedesk_app.py <output.xml> <servicedesk_api.cfg>
The output holds the token in plain text: delete it after importing.
"""
import configparser
import re
import sys
import xml.dom.minidom as md
from pathlib import Path
from xml.sax.saxutils import escape

out = sys.argv[1]
cfg = configparser.ConfigParser()
cfg.read(sys.argv[2])
token = cfg.get("auth", "apiToken")
APP = "Lab SolarWinds Service Desk"
PLAIN = ["id", "name", "email", "title", "department", "role", "disabled"]
ACCT = {a: a for a in PLAIN}
ACCT["groups"] = "group_ids"
GRP = {a: a for a in ["id", "name", "description"]}


def q(s):
    return escape(s, {'"': "&quot;"})


def op(seq, name, method, url, body="", root=None, mapping=None):
    m = f'''<Map>
<entry key="uniqueNameForEndPoint" value="{name}"/>
<entry key="operationType" value="{name}"/>
<entry key="sequenceNumberForEndpoint" value="{seq}"/>
<entry key="httpMethodType" value="{method}"/>
<entry key="contextUrl" value="{q(url)}"/>
<entry key="header"><value><Map>
<entry key="Accept" value="application/json"/>
<entry key="Content-Type" value="application/json"/>
<entry key="X-Samanage-Authorization" value="Bearer $application.accesstoken$"/>
</Map></value></entry>
<entry key="body"><value><Map>
<entry key="bodyFormat" value="raw"/>
<entry key="jsonBody" value="{q(body)}"/>
</Map></value></entry>
<entry key="responseCode"><value><List><String>2**</String></List></value></entry>
'''
    if root:
        m += f'<entry key="rootPath" value="{root}"/>\n'
    if mapping:
        m += '<entry key="resMappingObj"><value><Map>\n'
        m += "".join(f'<entry key="{a}" value="{b}"/>\n' for a, b in mapping.items()) + "</Map></value></entry>\n"
    return m + "</Map>\n"


create = '{"user": {"name": "$plan.name$", "email": "$plan.email$", "title": "$plan.title$", "department": "$plan.department$"}}'
USER = "/users/$plan.nativeIdentity$.json"
MEMBER = "/memberships.json?group_id=$plan.groups$&user_id=$plan.nativeIdentity$"
ops = (op(1, "Test Connection", "GET", "/groups.json")
       + op(2, "Account Aggregation", "GET", "/users.json", "", "$", ACCT)
       + op(3, "Group Aggregation", "GET", "/groups.json", "", "$", GRP)
       + op(4, "Get Object", "GET", "/users/$getobject.nativeIdentity$.json", "", "$", ACCT)
       + op(5, "Create Account", "POST", "/users.json", create, "$", ACCT)
       + op(6, "Add Entitlement", "POST", MEMBER, "", "$", ACCT)
       + op(7, "Remove Entitlement", "DELETE", MEMBER, "", "$", ACCT)
       + op(8, "Disable Account", "PUT", USER, '{"user": {"disabled": true}}', "$", ACCT)
       + op(9, "Enable Account", "PUT", USER, '{"user": {"disabled": false}}', "$", ACCT)
       + op(10, "Delete Account", "DELETE", USER))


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
<entry key="authenticationMethod" value="API Token"/>
<entry key="accesstoken" value="{q(token)}"/>
<entry key="genericWebServiceBaseUrl" value="http://127.0.0.1:8100"/>
<entry key="timeoutInSeconds" value="60"/>
<entry key="enableStatus" value="disabled=false"/>
<entry key="httpCookieSpecsStandard" value="true"/>
<entry key="enableHasMore"><value><Boolean>false</Boolean></value></entry>
<entry key="fixedPlanMultivaluedAttribute" value="true"/>
<entry key="connectionParameters"><value><List>
{ops}</List></value></entry>
<entry key="sysDescriptions"><value><Map>
<entry key="en_US" value="Practice copy of a SolarWinds Service Desk style API (localhost:8100). Not SolarWinds software."/>
</Map></value></entry>
  </Map></Attributes>
  <Owner><Reference class="sailpoint.object.Identity" name="spadmin"/></Owner>
  <ProvisioningForms>
    <Form name="Service Desk Create Account" objectType="account" type="Create">
      <Section name="Section 1">
{fld("name", "Name", "return identity.getDisplayName();", True)}{fld("email", "Email", "return identity.getEmail();", True)}{fld("title", "Job Title", 'return identity.getAttribute("jobTitle");')}{fld("department", "Department", 'return identity.getAttribute("department");')}      </Section>
    </Form>
  </ProvisioningForms>
  <Schemas>
    <Schema displayAttribute="name" groupAttribute="groups" identityAttribute="id" instanceAttribute="" nativeObjectType="user" objectType="account">
{"".join(attr(a) for a in PLAIN)}<AttributeDefinition entitlement="true" managed="true" multi="true" name="groups" schemaObjectType="group" type="string"/>
    </Schema>
    <Schema descriptionAttribute="description" displayAttribute="name" identityAttribute="id" instanceAttribute="" nativeObjectType="group" objectType="group">
{"".join(attr(a) for a in GRP)}    </Schema>
  </Schemas>
</Application>
{tasks}</sailpoint>
'''
md.parseString(xml.encode())  # stop on malformed XML
Path(out).write_text(xml, encoding="utf-8")
print("wrote", out)
