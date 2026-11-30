"""Builds Application-VaultLab-PAM.xml from SailPoint's Privileged Account Management template
(WEB-INF/config/pam/pamconnectorregistry.xml), pointed at the VaultLab PAM SCIM service.
Usage: python -I build_vaultlab_pam_app.py <pamconnectorregistry.xml> <out.xml> <bearer token>"""
import re, sys, xml.dom.minidom as md
from xml.sax.saxutils import escape
tpl, out, token = sys.argv[1:4]
t = open(tpl, encoding="utf-8").read()
app = t[t.index("<Application "):t.index("</Application>") + len("</Application>")]
app = app.replace('name="Privileged Account Management"', 'name="VaultLab PAM"', 1)
extra = f'''                      <entry key="host" value="http://127.0.0.1:8099/scim/v2"/>
                      <entry key="authType" value="oauthBearer"/>
                      <entry key="oauthBearerToken" value="{escape(token)}"/>
                      <entry key="sysDescriptions">
                        <value><Map><entry key="en_US" value="VaultLab, a fictional privileged access vault (SCIM 2.0 + PAM extensions, lab mock on localhost:8099)."/></Map></value>
                      </entry>
'''
i = app.index("<Map>", app.index("<Attributes>")) + len("<Map>")
app = app[:i] + "\n" + extra + app[i:]
app = re.sub(r"(<Application [^>]*>)", r'''\1
    <AccountCorrelationConfig>
      <Reference class="sailpoint.object.CorrelationConfig" name="VaultLab PAM Correlation"/>
    </AccountCorrelationConfig>''', app, count=1)
app = app.replace("<Schemas>", '''<Owner>
      <Reference class="sailpoint.object.Identity" name="spadmin"/>
    </Owner>
    <Schemas>''', 1)
xml = '''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="VaultLab PAM Correlation">
  <AttributeAssignments>
    <Filter operation="EQ" property="email" value="emails.work.primary.value"/>
  </AttributeAssignments>
</CorrelationConfig>
''' + app + "\n</sailpoint>\n"
md.parseString(xml.encode())
open(out, "w", encoding="utf-8").write(xml)
print("wrote", out)
