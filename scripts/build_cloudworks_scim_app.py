"""Builds Application-CloudWorks-SCIM.xml from SailPoint's SCIM 2.0 connector template, pointed at the CloudWorks lab mock.
Usage: python -I build_cloudworks_scim_app.py <template SCIM2.0.xml> <out.xml> <bearer token>"""
import re, sys, xml.dom.minidom as md
from xml.sax.saxutils import escape
tpl, out, token = sys.argv[1:4]
t = open(tpl, encoding="utf-8").read()
app = t[t.index("<Application"):t.index("</Application>") + len("</Application>")]
app = app.replace('name="SCIM 2.0"', 'name="CloudWorks (SCIM 2.0)"', 1)
app = app.replace('<entry key="authType" value="oauth2"/>', '<entry key="authType" value="oauthBearer"/>', 1)
extra = f'''        <entry key="host" value="http://127.0.0.1:8098/scim/v2"/>
        <entry key="oauthBearerToken" value="{escape(token)}"/>
        <entry key="sysDescriptions">
          <value><Map><entry key="en_US" value="CloudWorks, a fictional SaaS app exposing a SCIM 2.0 API (lab mock on localhost:8098)."/></Map></value>
        </entry>
'''
i = app.index("<Map>", app.index("<Attributes>")) + len("<Map>")
app = app[:i] + "\n" + extra + app[i:]
app = re.sub(r"(<Application [^>]*>)", r'''\1
    <AccountCorrelationConfig>
      <Reference class="sailpoint.object.CorrelationConfig" name="CloudWorks Correlation"/>
    </AccountCorrelationConfig>''', app, count=1)
app = app.replace("<Schemas>", '''<Owner>
      <Reference class="sailpoint.object.Identity" name="spadmin"/>
    </Owner>
    <Schemas>''', 1)
xml = '''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="CloudWorks Correlation">
  <AttributeAssignments>
    <Filter operation="EQ" property="employeeId" value="employeeNumber"/>
  </AttributeAssignments>
</CorrelationConfig>
''' + app + "\n</sailpoint>\n"
md.parseString(xml.encode())
open(out, "w", encoding="utf-8").write(xml)
print("wrote", out)
