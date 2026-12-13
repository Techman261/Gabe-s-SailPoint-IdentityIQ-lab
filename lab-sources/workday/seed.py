"""One-time setup for the practice Workday API: makes workers from people.json and a random OAuth client.

people.json comes from the IdentityIQ rule "Workday Lab Export People". People with no email (placeholder
identities made for orphan and service accounts) are left out. Never overwrites existing files.
"""
import hashlib
import json
import os
import secrets

H = os.path.dirname(os.path.abspath(__file__))
cfg, dat = os.path.join(H, "workday_api.cfg"), os.path.join(H, "workday_data.json")
if not os.path.exists(cfg):
    with open(cfg, "w") as f:
        f.write("# Lab-only OAuth client for the practice Workday API.\n[oauth]\nclientId = sailpoint-iiq\n"
                "clientSecret = " + secrets.token_hex(24) + "\n")
if not os.path.exists(dat):
    with open(os.path.join(H, "people.json"), encoding="utf-8") as f:
        people = [p for p in json.load(f) if p["email"]]

    def wid(emp):  # Workday IDs are 32 hex characters
        return hashlib.md5(("lab-worker-" + emp).encode()).hexdigest()

    org = {}
    by_name = {p["name"]: p for p in people}
    workers = []
    for p in people:
        dept = p["department"] or "Unassigned"
        org.setdefault(dept, hashlib.md5(("lab-org-" + dept).encode()).hexdigest())
        mgr = by_name.get(p["manager"])
        workers.append({
            "id": wid(p["employeeId"]),
            "descriptor": p["displayName"],
            "workerId": p["employeeId"],
            "firstName": p["firstName"],
            "lastName": p["lastName"],
            "primaryWorkEmail": p["email"],
            "primaryWorkPhone": p["phone"],
            "businessTitle": p["jobTitle"],
            "primarySupervisoryOrganization": {"id": org[dept], "descriptor": dept},
            "location": {"descriptor": p["location"]},
            "manager": {"id": wid(mgr["employeeId"]), "descriptor": mgr["displayName"], "workerId": mgr["employeeId"]} if mgr else None,
            "hireDate": p["startDate"],
            "terminationDate": p["endDate"],
            "active": not p["inactive"],
            "workerType": "Employee",
        })
    with open(dat, "w", encoding="utf-8") as f:
        json.dump({"workers": workers}, f, indent=2)
    print(len(workers), "workers")
