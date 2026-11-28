"""Builds Application-LabOkta.xml from SailPoint's Okta connector template, pointed at the Okta lab mock.
Usage: python -I build_lab_okta_app.py <template Okta.xml> <out.xml> <api token>"""
import re, sys, xml.dom.minidom as md
from xml.sax.saxutils import escape
tpl, out, token = sys.argv[1:4]
t = open(tpl, encoding="utf-8").read()
app = t[t.index("<Application"):t.index("</Application>") + len("</Application>")]
app = app.replace('name="Okta" type="Okta"', 'name="Lab Okta" type="Okta"', 1)
extra = f'''        <entry key="host" value="http://127.0.0.1:8097"/>
        <entry key="authtype" value="API Token"/>
        <entry key="apiToken" value="{escape(token)}"/>
        <entry key="pageSize" value="200"/>
        <entry key="sysDescriptions">
          <value><Map><entry key="en_US" value="Lab mock of an Okta org (localhost:8097), not a real Okta tenant."/></Map></value>
        </entry>
'''
i = app.index("<Map>", app.index("<Attributes>")) + len("<Map>")
app = app[:i] + "\n" + extra + app[i:]
app = re.sub(r"(<Application [^>]*>)", r'''\1
    <AccountCorrelationConfig>
      <Reference class="sailpoint.object.CorrelationConfig" name="Lab Okta Correlation"/>
    </AccountCorrelationConfig>''', app, 1)
app = app.replace("<Schemas>", '''<Owner>
      <Reference class="sailpoint.object.Identity" name="spadmin"/>
    </Owner>
    <Schemas>''', 1)
xml = '''<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">
<sailpoint>
<CorrelationConfig name="Lab Okta Correlation">
  <AttributeAssignments>
    <Filter operation="EQ" property="employeeId" value="employeeNumber"/>
  </AttributeAssignments>
</CorrelationConfig>
''' + app + "\n</sailpoint>\n"
md.parseString(xml.encode())
open(out, "w", encoding="utf-8").write(xml)
print("wrote", out)
