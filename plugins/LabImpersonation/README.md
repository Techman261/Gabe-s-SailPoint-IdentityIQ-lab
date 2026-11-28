# Lab Impersonation plugin (IdentityIQ 8.5 lab)

A small, lab-only plugin. A System Administrator can see IdentityIQ as another user. It is not SailPoint's official plugin.

- **Open it:** `http://localhost:8080/identityiq/plugins/pluginPage.jsf?pn=LabImpersonation`
  (or Gear → Plugins → Lab Impersonation)
- **Start:** click **Impersonate** next to a user. The session switches to that user through IdentityIQ's own
  `LoginService.writeIdentitySession`, and the original admin is remembered in the HTTP session.
- **Stop:** click the red **Stop impersonating** banner at the bottom of any page.
- **Safeguards:**
  - Only System Administrators can start impersonating or search (`@SystemAdmin`).
  - You can't impersonate other System Administrators, workgroups, inactive identities or yourself.
  - While impersonating, admin endpoints return 403, so you can't impersonate again from inside an impersonated session.
- **Audit:** each start and stop is saved as an AuditEvent with the action `LabImpersonationStart` / `LabImpersonationStop`
  (source = admin, target = user, string1 = detail, string2 = client IP).

## Files
- `src/com/lab/impersonation/ImpersonationResource.java`: the REST API (`/identityiq/plugin/rest/labimpersonation/...`)
  - `GET status` (any user), `GET identities?q=` (admin), `POST start/{name}` (admin), `POST stop` (impersonated session)
- `ui/page.xhtml`, `ui/js/page.js`: the full-page user list
- `ui/js/banner.js`, `ui/css/labimp.css`: the banner snippet, loaded on every page
- `manifest.xml`: the plugin definition (fullPage, restResources, snippets)

## Rebuild and install
Compile against `identityiq.jar`, `jakarta.ws.rs-api-2.1.6.jar` and Tomcat's `servlet-api.jar` with `--release 17`.
Put `manifest.xml`, `lib/lab-impersonation.jar` and `ui/` into a zip, raise the version in `manifest.xml`, then run
`plugin install <zip>` in `iiq console`, or upload the zip under Gear → Plugins → New.

Note: don't build REST URLs with `PluginHelper.getPluginRestUrl()`, because it double-encodes names that contain spaces.
