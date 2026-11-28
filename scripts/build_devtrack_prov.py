"""Builds Application-DevTrack-prov.xml: current DevTrack export + provisioning operations + create policy."""
import re, sys, xml.dom.minidom as md
from xml.sax.saxutils import escape
d = sys.argv[1]
cur = open(d + r'\Application-DevTrack.current.txt', encoding='utf8').read()
app = cur[cur.index('<Application'):cur.rindex('</Application>') + len('</Application>')]

def op(seq, name, optype, method, url, body="", root=None, mapping=None):
    m = f'''<Map>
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
        for a in mapping:
            m += f'                      <entry key="{a}" value="{a}"/>\n'
        m += '                    </Map>\n                  </value>\n                </entry>\n'
    return m + '              </Map>\n              '

acct = ["id", "username", "employeeId", "firstName", "lastName", "email", "status", "groups"]
create_body = '{"username": "$plan.username$", "employeeId": "$plan.employeeId$", "firstName": "$plan.firstName$", "lastName": "$plan.lastName$", "email": "$plan.email$", "status": "active"}'
new = (op(4, "Get Object", "Get Object", "GET", "/api/users/$getobject.nativeIdentity$", "", "$", acct)
       + op(5, "Create Account", "Create Account", "POST", "/api/users", create_body, "$", acct)
       + op(6, "Add Entitlement", "Add Entitlement", "POST", "/api/users/$plan.nativeIdentity$/groups/$plan.groups$", "", "$", acct)
       + op(7, "Remove Entitlement", "Remove Entitlement", "DELETE", "/api/users/$plan.nativeIdentity$/groups/$plan.groups$", "", "$", acct)
       + op(8, "Disable Account", "Disable Account", "PUT", "/api/users/$plan.nativeIdentity$", '{"status": "disabled"}', "$", acct)
       + op(9, "Enable Account", "Enable Account", "PUT", "/api/users/$plan.nativeIdentity$", '{"status": "active"}', "$", acct)
       + op(10, "Delete Account", "Delete Account", "DELETE", "/api/users/$plan.nativeIdentity$"))

i = app.index('<entry key="connectionParameters">')
pos = app.index('<List>', i)
depth = 0
for t in re.finditer(r'<List>|</List>', app[pos:]):
    depth += 1 if t.group() == '<List>' else -1
    if depth == 0:
        close = pos + t.start()
        break
app = app[:close] + new + app[close:]
app = app.replace('featuresString="NO_RANDOM_ACCESS"', 'featuresString="PROVISIONING, ENABLE"', 1)
app = re.sub(r'\s*<entry key="(acct|grp)Aggregation(Start|End)">\s*<value>\s*<Date>\d+</Date>\s*</value>\s*</entry>', '', app)

def fld(name, label, script, req=False):
    r = ' required="true"' if req else ''
    return f'''        <Field displayName="{label}" name="{name}"{r} type="string">
          <Script>
            <Source>{script}</Source>
          </Script>
        </Field>
'''
form = ('  <ProvisioningForms>\n    <Form name="DevTrack Create Account" objectType="account" type="Create">\n'
        '      <Attributes>\n        <Map>\n          <entry key="pageTitle" value="DevTrack Create Account"/>\n        </Map>\n      </Attributes>\n'
        '      <Section name="Section 1">\n'
        + fld("username", "Username", 'return identity.getFirstname().substring(0,1).toLowerCase() + identity.getLastname().toLowerCase();', True)
        + fld("employeeId", "Employee ID", 'return identity.getAttribute("employeeId");', True)
        + fld("firstName", "First Name", 'return identity.getFirstname();')
        + fld("lastName", "Last Name", 'return identity.getLastname();')
        + fld("email", "Email", 'return identity.getEmail();')
        + '      </Section>\n    </Form>\n  </ProvisioningForms>\n')
app = app.replace('  <Schemas>', form + '  <Schemas>', 1)

doc = md.parseString(app.encode())
for ent in doc.getElementsByTagName('entry'):
    if ent.getAttribute('key') == 'connectionParameters':
        lst = [c for c in ent.getElementsByTagName('value')[0].childNodes if c.nodeType == 1][0]
        maps = [c for c in lst.childNodes if c.nodeType == 1]
        print(len(maps), 'operations:', ', '.join(
            [x.getAttribute('value') for x in mp.getElementsByTagName('entry') if x.getAttribute('key') == 'operationType'][0] for mp in maps))
open(d + r'\Application-DevTrack-prov.xml', 'w', encoding='utf8').write(
    "<?xml version='1.0' encoding='UTF-8'?>\n<!DOCTYPE Application PUBLIC \"sailpoint.dtd\" \"sailpoint.dtd\">\n" + app)
