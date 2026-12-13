"""Builds the read-only "Lab Workday" Web Services application (practice Workday style API on port 8101) and its
account aggregation task.

Usage: python -I build_workday_app.py <output.xml> <workday_api.cfg>
Auth: OAuth2 client credentials. Accounts match people by Workday worker ID = identity employeeId.
The output holds the client secret in plain text: delete it after importing ("Workday Lab Setup" encrypts it).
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
APP = "Lab Workday"
WD = "http://127.0.0.1:8101"
ACCT = {
    "id": "id", "workerId": "workerId", "descriptor": "descriptor", "firstName": "firstName", "lastName": "lastName",
    "email": "primaryWorkEmail", "phone": "primaryWorkPhone", "businessTitle": "businessTitle",
    "supervisoryOrganization": "primarySupervisoryOrganization.descriptor", "location": "location.descriptor",
    "managerWorkerId": "manager.workerId", "managerName": "manager.descriptor", "hireDate": "hireDate",
    "terminationDate": "terminationDate", "active": "active", "workerType": "workerType",
}


def q(s):
    return escape(s, {'"': "&quot;"})


def op(seq, name, url, root=None, mapping=None):
    m = f'''<Map>
<entry key="uniqueNameForEndPoint" value="{name}"/>
<entry key="operationType" value="{name}"/>
<entry key="sequenceNumberForEndpoint" value="{seq}"/>
<entry key="httpMethodType" value="GET"/>
<entry key="contextUrl" value="{q(url)}"/>
<entry key="header"><value><Map>
<entry key="Accept" value="application/json"/>
<entry key="Authorization" value="Bearer $application.accesstoken$"/>
</Map></value></entry>
<entry key="body"><value><Map><entry key="bodyFormat" value="raw"/><entry key="jsonBody" value=""/></Map></value></entry>
<entry key="responseCode"><value><List><String>2**</String></List></value></entry>
'''
    if root:
        m += f'<entry key="rootPath" value="{root}"/>\n'
    if mapping:
        m += '<entry key="resMappingObj"><value><Map>\n'
        m += "".join(f'<entry key="{a}" value="{b}"/>\n' for a, b in mapping.items()) + "</Map></value></entry>\n"
    return m + "</Map>\n"


ops = (op(1, "Test Connection", "/workers?limit=1")
       + op(2, "Account Aggregation", "/workers?limit=100&offset=0", "$.data", ACCT)
       + op(3, "Get Object", "/workers/$getobject.nativeIdentity$", "$", ACCT))

src = Path(__file__).parent.parent / "backup/iiq-export/TaskDefinition/TaskDefinition-DevTrack-Account-Aggregation.xml"
t = src.read_text(encoding="utf-8")
t = t[t.index("<TaskDefinition"):].replace("DevTrack", APP)
task = re.sub(r'\s*<entry key="TaskDefinition\.run[^>]*/>', "", t)

xml = f'''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="{APP} Correlation">
  <AttributeAssignments><Filter operation="EQ" property="employeeId" value="workerId"/></AttributeAssignments>
</CorrelationConfig>
<Application connector="sailpoint.connector.webservices.WebServicesConnector" featuresString="" icon="enterpriseIcon" name="{APP}" profileClass="" type="Web Services">
  <AccountCorrelationConfig><Reference class="sailpoint.object.CorrelationConfig" name="{APP} Correlation"/></AccountCorrelationConfig>
  <Attributes><Map>
<entry key="formPath" value="WebServicesAttributesForm.xhtml"/>
<entry key="encrypted" value="accesstoken,refresh_token,oauth_token_info,client_secret,private_key,private_key_password,clientCertificate,clientKeySpec,resourceOwnerPassword,custom_auth_token_info,password"/>
<entry key="version" value="v2"/>
<entry key="templateApplication" value="Web Services"/>
<entry key="authenticationMethod" value="OAuth2Login"/>
<entry key="grant_type" value="CLIENT_CREDENTIALS"/>
<entry key="token_url" value="{WD}/ccx/oauth2/lab/token"/>
<entry key="client_id" value="{q(cfg.get("oauth", "clientId"))}"/>
<entry key="client_secret" value="{q(cfg.get("oauth", "clientSecret"))}"/>
<entry key="genericWebServiceBaseUrl" value="{WD}/ccx/api/v1/lab"/>
<entry key="timeoutInSeconds" value="60"/>
<entry key="enableStatus" value="active=true"/>
<entry key="httpCookieSpecsStandard" value="true"/>
<entry key="enableHasMore"><value><Boolean>false</Boolean></value></entry>
<entry key="connectionParameters"><value><List>
{ops}</List></value></entry>
<entry key="sysDescriptions"><value><Map>
<entry key="en_US" value="Practice copy of a Workday style HR API (localhost:8101, tenant lab). Read-only. Not Workday software."/>
</Map></value></entry>
  </Map></Attributes>
  <Owner><Reference class="sailpoint.object.Identity" name="spadmin"/></Owner>
  <Schemas>
    <Schema displayAttribute="descriptor" identityAttribute="id" instanceAttribute="" nativeObjectType="worker" objectType="account">
{"".join(f'<AttributeDefinition name="{a}" type="string"/>{chr(10)}' for a in ACCT)}    </Schema>
  </Schemas>
</Application>
{task}
</sailpoint>
'''
md.parseString(xml.encode())  # stop on malformed XML
Path(out).write_text(xml, encoding="utf-8")
print("wrote", out)
