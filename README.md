# Gabe's SailPoint IdentityIQ Lab

Configuration-as-code backup of a single-PC **SailPoint IdentityIQ 8.5** lab (Tomcat 9.0.118, Java 21, MySQL 8.4) with ten connected applications (including SCIM 2.0, a ticketing integration, an Okta connector, a PAM vault, Keycloak and a Workday style HR feed), SAML single sign-on through Keycloak, a role model, a leaver workflow, Lifecycle Manager, provisioning rules and a lab plugin. Snapshot updated 2026-12-20.

> **No secrets and no SailPoint product files are in this repo.** Passwords are replaced with `CHANGE_ME`. The IdentityIQ WAR/JARs, the database dump and course material are not included: SailPoint software is licensed, and a database dump holds credentials that can be recovered.

## What's here

| Folder | Contents |
| --- | --- |
| `iiq-config/Application` | HR Employees (Delimited File, authoritative), DevTrack (Web Services, read-write, 10 operations + create policy + before/after provisioning rules), Lab LDAP (OpenLDAP - Direct) |
| `iiq-config/Application` (cont.) | HelpTrack Ticketing (Web Services): provisioning opens help-desk tickets; access changes only when an agent closes the ticket, and aggregation confirms it |
| `iiq-config/Application` (cont.) | Lab Okta (SailPoint Okta connector) pointed at a local Okta-compatible mock; 18 users, 6 groups, 3 apps |
| `iiq-config/Application` (cont.) | CloudWorks (SCIM 2.0 connector) against a standards-compliant lab SCIM 2.0 service; schema discovered from `/Schemas`, bearer-token auth, aggregation and provisioning |
| `iiq-config/Application` (cont.) | VaultLab PAM (SailPoint Privileged Account Management connector, SCIM 2.0 + PAM schemas): safes, privileged accounts, vault users and groups |
| `iiq-config/Application` (cont.) | Lab SolarWinds Service Desk (Web Services) against a practice API; not SolarWinds software and not affiliated with SolarWinds; 17 users, 4 groups |
| `iiq-config/Rule/Rules-Keycloak*.xml` | Lab Keycloak (Web Services, OAuth2 client credentials) against the Keycloak admin REST API: users, groups, create/disable/enable/delete, group add/remove; plus SAML sign-in: `Keycloak SAML Correlation` (NameID email to identity), `Keycloak SAML Setup`, `Keycloak SAML Off` |
| `iiq-config/Rule/Rules-Workday.xml` | Lab Workday (Web Services, read-only, OAuth2 client credentials) against a practice Workday style REST API; not Workday software and not affiliated with Workday. 34 workers matched to identities by worker ID = Employee ID; terminated workers aggregate as disabled. `Workday Lab Setup` (encrypts the secret, tests, aggregates, checks correlation) and `Workday Lab Schedule` (aggregation daily at 6:00 AM and 4:00 PM US Eastern, cron `0 0 6,16 * * ?`) |
| `iiq-config/Bundle/Roles-Lab.xml` | Role model (built by `scripts/build_lab_roles.py`): 9 IT roles that map entitlements across the applications (Employee Base, Engineering, Security Operations, IT Service Desk, Finance, Finance Approver, Sales, HR, IAM Administration) and 8 business roles assigned by department or job title that require or permit them. `iiq-config/Rule/Rules-LabRoles.xml`: `Lab Roles Refresh` refreshes assignments and detection without provisioning and reports per role |
| `iiq-config/Workflow/Workflow-LabLeaver.xml` | Leaver: workflow `Lab Leaver - Remove All Entitlements` and its IdentityTrigger (inactive false to true). Removes every entitlement from every provisionable account and all assigned roles through LCM Provisioning (no approvals, recorded as an access request); accounts are kept. `iiq-config/Rule/Rules-LabLeaver.xml`: `Lab Leaver Test` (end-to-end trigger test), `Lab Leaver Backfill` (people terminated before the trigger existed), `Lab Leaver Status`. Business roles assign to active people only, so leavers' roles are not given back |
| `iiq-config/Rule/Rule-GroupDisplayNameFromSource.xml` | Group Aggregation Refresh rule: keeps entitlement display names (and descriptions, where the schema names a description attribute) in step with the source. Group aggregation alone sets the display name only when it first creates an entitlement. `Rule-Lab-AttachGroupRule.xml` attaches it to every group aggregation task without a refresh rule, runs them and lists what changed. Display names edited in IdentityIQ are overwritten by the source |
| `iiq-config/TargetSource` | VaultLab Safe Permissions: PAM collector that maps safe rights (Use/Retrieve/List accounts, Manage safe) to identities and vault groups |
| `iiq-config/Rule` | `HR - Inactive From Status`, `DevTrack - Before Provisioning`, `DevTrack - After Provisioning`, plus three lab test rules |
| `iiq-config/CorrelationConfig` | Account correlation by Employee ID for each application |
| `iiq-config/ObjectConfig` | Identity mappings: names, email, Employee ID, department, location, job title, manager, inactive |
| `iiq-config/TaskDefinition` | Aggregation tasks for all eight applications, plus the VaultLab PAM target (safe permission) aggregation |
| `lab-sources/hr` | `HR_Employees.csv`: 30 made-up employees (authoritative feed) |
| `lab-sources/devtrack` | DevTrack mock REST API (Python, port 8095) and its data |
| `lab-sources/helptrack` | HelpTrack mock ticketing API (Python, port 8096): tickets plus the Finance Ledger accounts they fulfil |
| `lab-sources/oktamock` | Okta-compatible lab mock (Python, port 8097, SSWS token auth) and its data; not affiliated with Okta |
| `lab-sources/scimmock` | CloudWorks SCIM 2.0 service provider (Python, port 8098, RFC 7643/7644, bearer token) and its data |
| `lab-sources/servicedesk` | Practice SolarWinds Service Desk style API (Python, port 8100, token header) and its data |
| `lab-sources/workday` | Practice Workday style REST API (Python, port 8101, tenant `lab`, OAuth2 client credentials, `/ccx/api/v1/lab/workers`); `seed.py` builds the workers from `people.json` (exported from IdentityIQ by `Workday Lab Export People`) |
| `lab-sources/pamvault` | VaultLab lab PAM vault (Python, port 8099, SCIM 2.0 + PAM extension, bearer token): 4 safes, 8 privileged accounts, 10 users, 4 groups, 10 safe permissions |
| `lab-sources/keycloak` | `setup_realm.py` builds Keycloak 26 realm `lab` (20 users from HR plus one orphan, 4 groups, the connector client and the SAML client `identityiq`); `test_saml_login.py` tests SAML sign-in without a browser. Keycloak itself is not included: download it from keycloak.org |
| `lab-sources/ldap` | Lab directory LDIF (17 users, 5 groups) for the UnboundID in-memory LDAP server (port 1389) |
| `learning` | BeanShell, rules and workflows course exercises (L01-L09): query, correlation, provisioning plan, rule library, workflow and approval workflow, each tested in the lab; `run-*.txt` are the `iiq console` command files that import and run them |
| `plugins/LabImpersonation` | Source of the lab Impersonation plugin (REST resource, page, banner snippet) |
| `scripts` | `start-iiq.ps1` (starts MySQL, Tomcat, DevTrack, HelpTrack, Okta-mock, CloudWorks SCIM, VaultLab PAM, Service Desk and Workday APIs, Lab LDAP, Keycloak), MySQL `my.ini`, XML builders for the Web Services applications |

All people and data are fictional (`example.com` addresses).

## Restore onto a fresh IdentityIQ 8.5

1. Install IdentityIQ 8.5 (your licensed WAR) on Tomcat 9 with a MySQL 8.4 database, import `init.xml` and, for access requests, `init-lcm.xml`; for VaultLab PAM also `init-pam.xml`. MySQL 8.4 needs `mysql_native_password=ON` (see `scripts/mysql/my.ini`).
2. Set the lab credentials:
    - copy each `*.cfg.example` (in `lab-sources/devtrack`, `lab-sources/helptrack`, `lab-sources/oktamock`, `lab-sources/scimmock`, `lab-sources/pamvault`, `lab-sources/servicedesk`, `lab-sources/ldap`) to the same name without `.example`, then choose passwords;
    - replace `CHANGE_ME` in `lab-sources/ldap/lab-directory.ldif` (test users' password).
3. Start the data sources: `python -I lab-sources/devtrack/devtrack_api.py`, `python -I lab-sources/helptrack/helptrack_api.py`, `python -I lab-sources/oktamock/okta_mock.py`, `python -I lab-sources/scimmock/scim_server.py`, `python -I lab-sources/pamvault/pam_vault.py`, `python -I lab-sources/servicedesk/servicedesk_api.py`, and the LDAP server as in `scripts/start-iiq.ps1` (needs `unboundid-ldapsdk-7.0.6.jar` from Maven Central).
4. Import the configuration in `iiq console`, in this order:
    1. `iiq-config/Rule/*`
    2. `iiq-config/CorrelationConfig/*`
    3. `iiq-config/Application/*`
    4. `iiq-config/ObjectConfig/ObjectConfig-Identity.xml`
    5. `iiq-config/TargetSource/*`
    6. `iiq-config/TaskDefinition/*`

    Example: `import iiq-config/Rule/Rule-HR-Inactive-From-Status.xml`
5. In the UI, open DevTrack and Lab LDAP → Configuration → enter the passwords you chose in step 2 → **Test Connection** → Save. Edit the HR Employees file path to where the CSV lives.
6. Run the tasks from Setup → Tasks: HR Employees Aggregation, Refresh Identity Cube, then each Group Aggregation followed by its Account Aggregation, and finally VaultLab PAM Target Aggregation.
7. Owners (after aggregation): run the rules `Lab Connector Workgroups` and then `Lab Connector Workgroup Ownership`. They create one workgroup per connector, owned by and including Gabe Itegbe, and make it own the connector and its requestable entitlements. The exported applications still list spadmin as owner.
8. Keycloak and SAML sign-in (optional):
    1. Unzip Keycloak 26 to `<SailPoint>/keycloak`. Start it once with `KC_BOOTSTRAP_ADMIN_USERNAME` and `KC_BOOTSTRAP_ADMIN_PASSWORD` set: `bin\kc.bat start-dev --http-port=8180 --http-host=127.0.0.1`.
    2. Copy `lab-sources/keycloak/keycloak-lab.cfg.example` to `<SailPoint>/keycloak/keycloak-lab.cfg` with that admin, then run `python -I lab-sources/keycloak/setup_realm.py`.
    3. Run `python -I scripts/build_keycloak_app.py tmp.xml <SailPoint>/keycloak/keycloak-lab.cfg`, import `tmp.xml` and `iiq-config/Rule/Rules-Keycloak.xml`, delete `tmp.xml` (it holds the client secret), then run the rule `Keycloak Lab Setup` (encrypts the secret, tests the connection, aggregates).
    4. Import `iiq-config/Rule/Rules-Keycloak-SAML.xml` and run `Keycloak SAML Setup`. IdentityIQ then sends everyone to Keycloak to sign in. Local login stays at `/identityiq/login.jsf?prompt=true`; the rule `Keycloak SAML Off` turns SAML off.
9. Workday (optional): copy `lab-sources/workday` to `<SailPoint>/workday`, copy `workday_api.cfg.example` to `workday_api.cfg` with your own secret, delete `workday_data.json` if you want new workers from your own identities (run `Workday Lab Export People` first), run `python -I seed.py`, then start `workday_api.py`. Run `python -I scripts/build_workday_app.py tmp.xml <SailPoint>/workday/workday_api.cfg`, import `tmp.xml` and `iiq-config/Rule/Rules-Workday.xml`, delete `tmp.xml` (it holds the client secret), then run the rules `Workday Lab Setup` and `Workday Lab Schedule`.
10. Roles (after aggregation): import `iiq-config/Bundle/Roles-Lab.xml` and `iiq-config/Rule/Rules-LabRoles.xml`, then run `Lab Roles Refresh`. It assigns business roles and detects IT roles but provisions nothing.
11. Leaver (after roles): import `iiq-config/Workflow/Workflow-LabLeaver.xml` and `iiq-config/Rule/Rules-LabLeaver.xml`. Terminations are picked up by an identity refresh with "Process events" on; run `Lab Leaver Backfill` once for anyone already terminated.
12. Display names: import `iiq-config/Rule/Rule-GroupDisplayNameFromSource.xml` and `iiq-config/Rule/Rule-Lab-AttachGroupRule.xml`, then run `Lab Attach Group Display Name Rule` with the lab sources running.
13. Plugin: zip `manifest.xml`, `ui/` and a compiled `lib/lab-impersonation.jar` (see `plugins/LabImpersonation/README.md`), then install it under Gear → Plugins.

## Notes

- Run tasks from **Setup → Tasks**, not with `run` in `iiq console`: the console quits and kills the task.
- Lab LDAP's account search base must stay at `dc=lab,dc=local`, because the connector looks for group memberships under the account base.
- With SAML on, IdentityIQ needs Keycloak running to sign in. If Keycloak is down, use `/identityiq/login.jsf?prompt=true`.
- Keycloak 26.6 and later accept an admin REST API token only if it carries the admin API audience: give the connector client the `kc-admin-api` scope (`setup_realm.py` does this).
- Access requests show Complete only after **Perform Identity Request Maintenance** runs (2:00 AM daily).
