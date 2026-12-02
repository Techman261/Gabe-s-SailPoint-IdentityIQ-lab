"""One-time setup: makes fake users from the HR file and a random token. Never overwrites existing files."""
import csv
import json
import os
import secrets

H = os.path.dirname(os.path.abspath(__file__))
cfg, dat = os.path.join(H, "servicedesk_api.cfg"), os.path.join(H, "servicedesk_data.json")
if not os.path.exists(cfg):
    with open(cfg, "w") as f:
        f.write("# Lab-only token for the practice Service Desk.\n[auth]\napiToken = " + secrets.token_hex(24) + "\n")
if not os.path.exists(dat):
    groups = [("501", "IT Help Desk", "Answers IT tickets"), ("502", "Network Support", "Network incidents"),
              ("503", "Change Approvers", "Approves changes"), ("504", "Service Desk Admins", "Full control")]
    with open(os.path.join(H, "..", "connectors", "HR_Employees.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    pick = [r for r in rows if r["department"] == "IT"] + [r for r in rows if r["department"] in ("Finance", "HR")][:4]
    users = []
    for i, r in enumerate(pick):
        it = r["department"] == "IT"
        g = (["501"] if it else []) + (["502"] if it and i % 3 == 0 else []) + (["503"] if i in (0, 2) else []) + (["504"] if i == 0 else [])
        users.append(dict(id=str(9001 + i), name=r["displayName"], email=r["email"], title=r["title"], department=r["department"],
                          role="Service Agent User" if it else "Requester", disabled=r["status"] != "Active", group_ids=g))
    users.append(dict(id="9900", name="Old Vendor Login", email="vendor.support@partner.example.com", title="Contractor",
                      department="", role="Administrator", disabled=False, group_ids=["504"]))
    with open(dat, "w") as f:
        json.dump({"users": users, "groups": [dict(id=a, name=b, description=c) for a, b, c in groups]}, f, indent=2)
    print(len(users), "users,", len(groups), "groups")
