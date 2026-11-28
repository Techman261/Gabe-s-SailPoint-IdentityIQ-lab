"""Builds Application-HelpTrack.xml: a Web Services application whose provisioning operations open
HelpTrack tickets (ticket-based fulfillment) and whose aggregation reads the fulfilled accounts.

Usage: python -I build_helptrack_app.py <output.xml> <api password>
"""
import sys
import xml.dom.minidom as md
from xml.sax.saxutils import escape

out, api_password = sys.argv[1], sys.argv[2]
ACCT = ["id", "username", "employeeId", "displayName", "email", "status", "groups"]


def op(seq, name, optype, method, url, body="", root=None, mapping=None):
    m = f'''              <Map>
                <entry key="uniqueNameForEndPoint" value="{name}"/>
                <entry key="operationType" value="{optype}"/>
                <entry key="sequenceNumberForEndpoint" value="{seq}"/>
                <entry key="httpMethodType" value="{method}"/>
                <entry key="contextUrl" value="{escape(url)}"/>
                <entry key="header">
                  <value>
                    <Map>
                      <entry key="Accept" value="application/json"/>
                      <entry key="Content-Type" value="application/json"/>
                    </Map>
                  </value>
                </entry>
                <entry key="body">
                  <value>
                    <Map>
                      <entry key="bodyFormat" value="raw"/>
                      <entry key="jsonBody" value="{escape(body, {'"': '&quot;'})}"/>
                    </Map>
                  </value>
                </entry>
                <entry key="responseCode">
                  <value>
                    <List>
                      <String>2**</String>
                    </List>
                  </value>
                </entry>
'''
    if root:
        m += f'                <entry key="rootPath" value="{root}"/>\n'
    if mapping:
        m += '                <entry key="resMappingObj">\n                  <value>\n                    <Map>\n'
        m += ''.join(f'                      <entry key="{a}" value="{a}"/>\n' for a in mapping)
        m += '                    </Map>\n                  </value>\n                </entry>\n'
    return m + '              </Map>\n'


def ticket(action, extra=""):
    return '{"action": "%s", "account": "$plan.nativeIdentity$"%s}' % (action, extra)


create_body = ('{"action": "Create Account", "employeeId": "$plan.employeeId$", "username": "$plan.username$", '
               '"displayName": "$plan.displayName$", "email": "$plan.email$", "groups": "$plan.groups$"}')
ops = (op(1, "Test Connection", "Test Connection", "GET", "/api/health")
       + op(2, "Account Aggregation", "Account Aggregation", "GET", "/api/accounts", "", "$.accounts", ACCT)
       + op(3, "Group Aggregation", "Group Aggregation", "GET", "/api/groups", "", "$.groups", ["id", "name", "description"])
       + op(4, "Create Account (opens ticket)", "Create Account", "POST", "/api/tickets", create_body, "$",
            ["id", "username", "employeeId", "displayName", "email"])
       + op(5, "Add Entitlement (opens ticket)", "Add Entitlement", "POST", "/api/tickets", ticket("Add Entitlement", ', "group": "$plan.groups$"'))
       + op(6, "Remove Entitlement (opens ticket)", "Remove Entitlement", "POST", "/api/tickets", ticket("Remove Entitlement", ', "group": "$plan.groups$"'))
       + op(7, "Disable Account (opens ticket)", "Disable Account", "POST", "/api/tickets", ticket("Disable Account"))
       + op(8, "Enable Account (opens ticket)", "Enable Account", "POST", "/api/tickets", ticket("Enable Account"))
       + op(9, "Delete Account (opens ticket)", "Delete Account", "POST", "/api/tickets", ticket("Delete Account")))


def attr(n, extra="", desc=""):
    return f'      <AttributeDefinition name="{n}" type="string"{extra}>\n        <Description>{desc}</Description>\n      </AttributeDefinition>\n'


def fld(name, label, script, req=False):
    r = ' required="true"' if req else ''
    return (f'        <Field displayName="{label}" name="{name}"{r} type="string">\n'
            f'          <Script>\n            <Source>{script}</Source>\n          </Script>\n        </Field>\n')


xml = f'''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="HelpTrack Correlation">
  <AttributeAssignments>
    <Filter operation="EQ" property="employeeId" value="employeeId"/>
  </AttributeAssignments>
</CorrelationConfig>
<Application connector="sailpoint.connector.webservices.WebServicesConnector" featuresString="PROVISIONING, ENABLE, NO_RANDOM_ACCESS" icon="enterpriseIcon" name="HelpTrack Ticketing" profileClass="" type="Web Services">
  <AccountCorrelationConfig>
    <Reference class="sailpoint.object.CorrelationConfig" name="HelpTrack Correlation"/>
  </AccountCorrelationConfig>
  <Attributes>
    <Map>
      <entry key="formPath" value="WebServicesAttributesForm.xhtml"/>
      <entry key="encrypted" value="accesstoken,refresh_token,oauth_token_info,client_secret,private_key,private_key_password,clientCertificate,clientKeySpec,resourceOwnerPassword,custom_auth_token_info,password"/>
      <entry key="version" value="v2"/>
      <entry key="templateApplication" value="Web Services"/>
      <entry key="authenticationMethod" value="BasicLogin"/>
      <entry key="genericWebServiceBaseUrl" value="http://127.0.0.1:8096"/>
      <entry key="username" value="iiq-svc"/>
      <entry key="password" value="{escape(api_password)}"/>
      <entry key="timeoutInSeconds" value="60"/>
      <entry key="enableStatus" value="status=active"/>
      <entry key="httpCookieSpecsStandard" value="true"/>
      <entry key="enableHasMore">
        <value><Boolean>false</Boolean></value>
      </entry>
      <entry key="fixedPlanMultivaluedAttribute" value="true"/>
      <entry key="connectionParameters">
        <value>
          <List>
{ops}          </List>
        </value>
      </entry>
      <entry key="sysDescriptions">
        <value>
          <Map>
            <entry key="en_US" value="HelpTrack ticketing (mock, localhost:8096). Provisioning opens help-desk tickets; Finance Ledger access changes only when an agent closes the ticket."/>
          </Map>
        </value>
      </entry>
    </Map>
  </Attributes>
  <Owner>
    <Reference class="sailpoint.object.Identity" name="spadmin"/>
  </Owner>
  <ProvisioningForms>
    <Form name="HelpTrack Create Account" objectType="account" type="Create">
      <Attributes>
        <Map>
          <entry key="pageTitle" value="HelpTrack Create Account"/>
        </Map>
      </Attributes>
      <Section name="Section 1">
{fld("username", "Username", 'return identity.getFirstname().substring(0,1).toLowerCase() + identity.getLastname().toLowerCase();', True)}{fld("employeeId", "Employee ID", 'return identity.getAttribute("employeeId");', True)}{fld("displayName", "Display Name", 'return identity.getDisplayName();')}{fld("email", "Email", 'return identity.getEmail();')}      </Section>
    </Form>
  </ProvisioningForms>
  <Schemas>
    <Schema displayAttribute="username" groupAttribute="groups" identityAttribute="id" instanceAttribute="" nativeObjectType="user" objectType="account">
{attr("id", desc="Finance Ledger account id")}{attr("username")}{attr("employeeId")}{attr("displayName")}{attr("email")}{attr("status")}      <AttributeDefinition entitlement="true" managed="true" multi="true" name="groups" schemaObjectType="group" type="string">
        <Description>Finance Ledger access levels</Description>
      </AttributeDefinition>
    </Schema>
    <Schema displayAttribute="name" identityAttribute="id" instanceAttribute="" nativeObjectType="group" objectType="group">
{attr("id")}{attr("name")}{attr("description")}    </Schema>
  </Schemas>
</Application>
</sailpoint>
'''
md.parseString(xml.encode())  # fail fast on malformed XML
open(out, "w", encoding="utf-8").write(xml)
print("wrote", out)
