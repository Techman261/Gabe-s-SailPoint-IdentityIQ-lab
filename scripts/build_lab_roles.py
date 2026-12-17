"""Builds the lab role model: IT roles that map entitlements, and business roles assigned by department or job title.

Usage: python -I build_lab_roles.py <output.xml>
IT roles: every profile (one per application) must match for IdentityIQ to detect the role on someone.
Business roles: assigned by an identity selector and require (or permit) IT roles.
"""
import sys
import xml.dom.minidom as md
from pathlib import Path
from xml.sax.saxutils import escape

OWNER = "Gabe Itegbe"

# Application -> entitlement attribute values, by IT role.
IT_ROLES = {
    "Employee Base Access": ("Access every employee gets: VPN, chat, staff workspace, single sign-on.", {
        "Lab LDAP": ("groups", ["cn=VPN Users,ou=Groups,dc=lab,dc=local"]),
        "Lab Okta": ("groups", ["00geveryone00001"]),
        "CloudWorks (SCIM 2.0)": ("groups", ["85e8c601-1841-4d78-b1d7-f29536b48962"]),
        "Lab Keycloak": ("groups", ["f8132736-5856-4ded-8eea-348768f83a9f"]),
    }),
    "Engineering Access": ("Source control, engineering groups and workspace.", {
        "DevTrack": ("groups", ["grp-developers"]),
        "Lab Okta": ("groups", ["00gengineering01"]),
        "Lab Keycloak": ("groups", ["eff47bf1-c6c7-42b0-9e92-0741b5c34f42"]),
        "CloudWorks (SCIM 2.0)": ("groups", ["01ee229f-9749-4444-aa8b-ec396692ad05"]),
    }),
    "Security Operations Access": ("Security team groups, workspace and the vault's Security Operations group.", {
        "Lab Okta": ("groups", ["00gcybersec00001"]),
        "CloudWorks (SCIM 2.0)": ("groups", ["9756b92a-4139-406a-8bed-ef09803f673b"]),
        "VaultLab PAM": ("groups", ["b2a4d012-a03b-5ce9-bfa3-383a8c9cfe4c"]),
    }),
    "IT Service Desk Access": ("Service desk agent and DevTrack support access.", {
        "Lab SolarWinds Service Desk": ("groups", ["501"]),
        "DevTrack": ("groups", ["grp-support"]),
    }),
    "Finance Access": ("Finance share, finance workspace and finance apps.", {
        "Lab LDAP": ("groups", ["cn=Finance Share,ou=Groups,dc=lab,dc=local"]),
        "CloudWorks (SCIM 2.0)": ("groups", ["a387d674-b560-4e73-b1b7-5c60b07a97f1"]),
        "Lab Keycloak": ("groups", ["1d78e054-386f-4a4b-b205-e6250c5a1ffa"]),
    }),
    "Finance Approver Access": ("Invoice approval in the Finance Ledger (opens a HelpTrack ticket).", {
        "HelpTrack Ticketing": ("groups", ["fin-approver"]),
    }),
    "Sales Access": ("Sales team group, CRM app and CRM share.", {
        "Lab Okta": ("groups", ["00gsalesteam0001"]),
        "Lab LDAP": ("groups", ["cn=Sales CRM,ou=Groups,dc=lab,dc=local"]),
    }),
    "HR Access": ("HR portal.", {
        "Lab LDAP": ("groups", ["cn=HR Portal,ou=Groups,dc=lab,dc=local"]),
    }),
    "IAM Administration": ("Privileged: admin groups in the identity and IT tools. Permitted for IT, never assigned automatically.", {
        "Lab Okta": ("groups", ["00goktaadmins001"]),
        "Lab Keycloak": ("groups", ["704ada0d-dd93-46a6-a4a9-cc4ac7232aff"]),
        "Lab SolarWinds Service Desk": ("groups", ["504"]),
    }),
}

# name -> (description, selector terms {attribute: [values]} (OR), required IT roles, permitted IT roles)
ENGINEERS = ["Software Developer", "Systems Engineer", "Senior System Engineer", "Cloud Engineer"]
SECURITY = ["Security Analyst", "Lead Engineer Cybersecurity", "Manager Cybersecurity", "Senior Director Cybersecurity"]
BUSINESS = {
    "All Employees": ("Every person with an HR record.", ("employeeId", None), ["Employee Base Access"], []),
    "IT Department": ("Everyone in IT.", ("department", ["IT"]), ["IT Service Desk Access"], ["IAM Administration"]),
    "Software Engineer": ("Engineering job titles.", ("jobTitle", ENGINEERS), ["Engineering Access"], []),
    "Security Team": ("Cybersecurity and security analyst job titles.", ("jobTitle", SECURITY), ["Security Operations Access"], []),
    "Finance Department": ("Everyone in Finance.", ("department", ["Finance"]), ["Finance Access"], ["Finance Approver Access"]),
    "Finance Manager": ("Finance managers approve invoices.", ("jobTitle", ["Finance Manager"]), ["Finance Approver Access"], []),
    "Sales Department": ("Everyone in Sales.", ("department", ["Sales"]), ["Sales Access"], []),
    "HR Department": ("Everyone in HR.", ("department", ["HR"]), ["HR Access"], []),
}


def e(s):
    return escape(s, {'"': "&quot;"})


def owner():
    return f'  <Owner><Reference class="sailpoint.object.Identity" name="{OWNER}"/></Owner>\n'


def desc(text):
    return (f'  <Attributes><Map><entry key="sysDescriptions"><value><Map><entry key="en_US" value="{e(text)}"/></Map></value></entry>'
            f'</Map></Attributes>\n')


def refs(tag, names):
    if not names:
        return ""
    return f"  <{tag}>\n" + "".join(f'    <Reference class="sailpoint.object.Bundle" name="{n}"/>\n' for n in names) + f"  </{tag}>\n"


out = ['<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE sailpoint PUBLIC "sailpoint.dtd" "sailpoint.dtd">\n<sailpoint>\n']
for name, (text, apps) in IT_ROLES.items():
    x = f'<Bundle displayName="{name}" name="{name}" type="it">\n' + desc(text) + owner() + "  <Profiles>\n"
    for app, (attr, values) in apps.items():
        vals = "".join(f"<String>{e(v)}</String>" for v in values)
        x += (f'    <Profile>\n      <ApplicationRef><Reference class="sailpoint.object.Application" name="{e(app)}"/></ApplicationRef>\n'
              f'      <Constraints><Filter operation="CONTAINS_ALL" property="{attr}"><Value><List>{vals}</List></Value></Filter></Constraints>\n'
              "    </Profile>\n")
    out.append(x + "  </Profiles>\n</Bundle>\n")
for name, (text, (attr, values), req, permits) in BUSINESS.items():
    # Active people only, so a leaver's roles are not assigned again after the leaver workflow removes them.
    if values is None:  # anyone with a value
        match = f'<Filter operation="NOTNULL" property="{attr}"/>'
    else:
        vals = "".join(f"<String>{e(v)}</String>" for v in values)
        match = f'<Filter operation="IN" property="{attr}"><Value><List>{vals}</List></Value></Filter>'
    sel = (f'<CompoundFilter><CompositeFilter operation="AND">{match}'
           f'<Filter operation="EQ" property="inactive"><Value><Boolean/></Value></Filter></CompositeFilter></CompoundFilter>')
    out.append(f'<Bundle displayName="{name}" name="{name}" type="business">\n' + desc(text) + owner()
               + refs("Permits", permits) + refs("Requirements", req)
               + f"  <Selector><IdentitySelector>{sel}</IdentitySelector></Selector>\n</Bundle>\n")
out.append("</sailpoint>\n")
xml = "".join(out)
md.parseString(xml.encode())
Path(sys.argv[1]).write_text(xml, encoding="utf-8")
print("wrote", sys.argv[1], len(IT_ROLES), "IT roles,", len(BUSINESS), "business roles")
