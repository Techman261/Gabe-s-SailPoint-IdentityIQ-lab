package com.lab.impersonation;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import javax.ws.rs.Consumes;
import javax.ws.rs.GET;
import javax.ws.rs.POST;
import javax.ws.rs.Path;
import javax.ws.rs.PathParam;
import javax.ws.rs.Produces;
import javax.ws.rs.QueryParam;
import javax.ws.rs.core.Context;
import javax.ws.rs.core.MediaType;
import javax.ws.rs.core.Response;

import sailpoint.api.SailPointContext;
import sailpoint.object.AuditEvent;
import sailpoint.object.Filter;
import sailpoint.object.Identity;
import sailpoint.object.QueryOptions;
import sailpoint.rest.plugin.AllowAll;
import sailpoint.rest.plugin.BasePluginResource;
import sailpoint.rest.plugin.SystemAdmin;
import sailpoint.service.LoginService;
import sailpoint.service.SessionStorage;

/**
 * Lab Impersonation plugin REST API (base path: /identityiq/plugin/rest/labimpersonation).
 *
 * Only a System Administrator can start impersonating. The session is switched with IdentityIQ's own
 * LoginService.writeIdentitySession, the original admin is remembered in the HTTP session, and every
 * start/stop is written as an AuditEvent (actions LabImpersonationStart / LabImpersonationStop).
 * Other System Administrators, workgroups, inactive identities and yourself cannot be impersonated.
 */
@Path("labimpersonation")
@Produces(MediaType.APPLICATION_JSON)
@Consumes(MediaType.APPLICATION_JSON)
public class ImpersonationResource extends BasePluginResource {

    static final String ATT_ORIGINAL = "labImpersonation.originalUser";
    static final String ATT_TARGET = "labImpersonation.targetUser";
    static final String SYSADMIN = "SystemAdministrator";

    @Context
    private HttpServletRequest httpRequest;

    @Override
    public String getPluginName() {
        return "LabImpersonation";
    }

    /** Adapts an HttpSession to IdentityIQ's SessionStorage interface. */
    private static class HttpSessionStorage implements SessionStorage {
        private final HttpSession session;
        HttpSessionStorage(HttpSession session) { this.session = session; }
        public void put(String key, Object value) { session.setAttribute(key, value); }
        public Object get(String key) { return session.getAttribute(key); }
        public boolean containsKey(String key) { return session.getAttribute(key) != null; }
        public void remove(String key) { session.removeAttribute(key); }
    }

    private HttpSession session() {
        return httpRequest.getSession(false);
    }

    private static Map<String, Object> msg(String key, Object value) {
        Map<String, Object> m = new HashMap<>();
        m.put(key, value);
        return m;
    }

    private static Response error(Response.Status status, String message) {
        return Response.status(status).entity(msg("error", message)).build();
    }

    private void audit(String action, String source, String target, String detail) throws Exception {
        SailPointContext ctx = getContext();
        AuditEvent ev = new AuditEvent(source, action, target);
        ev.setApplication("LabImpersonation");
        ev.setString1(detail);
        ev.setString2(httpRequest.getRemoteAddr());
        ctx.saveObject(ev);
        ctx.commitTransaction();
    }

    /** Anyone may ask whether their session is currently impersonating (drives the banner). */
    @GET
    @Path("status")
    @AllowAll
    public Map<String, Object> status() throws Exception {
        Map<String, Object> m = new HashMap<>();
        HttpSession s = session();
        Object original = (s == null) ? null : s.getAttribute(ATT_ORIGINAL);
        m.put("impersonating", original != null);
        m.put("originalUser", original);
        m.put("currentUser", (s == null) ? null : s.getAttribute("principal"));
        return m;
    }

    /** Identities a System Administrator may impersonate, filtered by name/display name. */
    @GET
    @Path("identities")
    @SystemAdmin
    public List<Map<String, Object>> identities(@QueryParam("q") String q) throws Exception {
        SailPointContext ctx = getContext();
        QueryOptions qo = new QueryOptions();
        qo.addFilter(Filter.eq("workgroup", false));
        if (q != null && q.trim().length() > 0) {
            String t = q.trim();
            qo.addFilter(Filter.or(Filter.ignoreCase(Filter.like("name", t, Filter.MatchMode.ANYWHERE)),
                                   Filter.ignoreCase(Filter.like("displayName", t, Filter.MatchMode.ANYWHERE))));
        }
        qo.addOrdering("displayName", true);
        qo.setResultLimit(50);
        String me = getLoggedInUserName();
        List<Map<String, Object>> out = new ArrayList<>();
        Iterator<Identity> it = ctx.search(Identity.class, qo);
        while (it.hasNext()) {
            Identity i = it.next();
            Map<String, Object> row = new HashMap<>();
            row.put("name", i.getName());
            row.put("displayName", i.getDisplayableName());
            row.put("email", i.getEmail());
            row.put("department", i.getAttribute("department"));
            row.put("manager", i.getManager() == null ? null : i.getManager().getDisplayableName());
            String reason = blockReason(i, me);
            row.put("allowed", reason == null);
            row.put("blockedReason", reason);
            out.add(row);
        }
        return out;
    }

    private static String blockReason(Identity target, String me) {
        if (target.getName().equals(me)) return "This is you";
        if (target.isWorkgroup()) return "Workgroup";
        if (target.isInactive()) return "Inactive identity";
        if (target.getCapabilityManager().hasCapability(SYSADMIN)) return "System Administrator";
        return null;
    }

    /** Switch this session to the target identity. System Administrators only. */
    @POST
    @Path("start/{name}")
    @SystemAdmin
    public Response start(@PathParam("name") String name) throws Exception {
        HttpSession s = session();
        if (s == null) return error(Response.Status.UNAUTHORIZED, "No session");
        if (s.getAttribute(ATT_ORIGINAL) != null) {
            return error(Response.Status.CONFLICT, "Already impersonating; stop first");
        }
        SailPointContext ctx = getContext();
        String admin = getLoggedInUserName();
        Identity target = ctx.getObjectByName(Identity.class, name);
        if (target == null) return error(Response.Status.NOT_FOUND, "Identity not found: " + name);
        String reason = blockReason(target, admin);
        if (reason != null) return error(Response.Status.FORBIDDEN, "Cannot impersonate: " + reason);

        audit("LabImpersonationStart", admin, target.getName(), admin + " started impersonating " + target.getName());
        s.setAttribute(ATT_ORIGINAL, admin);
        s.setAttribute(ATT_TARGET, target.getName());
        LoginService.writeIdentitySession(new HttpSessionStorage(s), target);

        Map<String, Object> m = msg("impersonating", true);
        m.put("originalUser", admin);
        m.put("currentUser", target.getName());
        return Response.ok(m).build();
    }

    /** Return this session to the original administrator. Allowed for the impersonated session. */
    @POST
    @Path("stop")
    @AllowAll
    public Response stop() throws Exception {
        HttpSession s = session();
        Object original = (s == null) ? null : s.getAttribute(ATT_ORIGINAL);
        if (original == null) return error(Response.Status.BAD_REQUEST, "Not impersonating");
        SailPointContext ctx = getContext();
        Identity admin = ctx.getObjectByName(Identity.class, original.toString());
        if (admin == null) return error(Response.Status.INTERNAL_SERVER_ERROR, "Original user no longer exists");
        Object target = s.getAttribute(ATT_TARGET);

        LoginService.writeIdentitySession(new HttpSessionStorage(s), admin);
        s.removeAttribute(ATT_ORIGINAL);
        s.removeAttribute(ATT_TARGET);
        audit("LabImpersonationStop", admin.getName(), String.valueOf(target), admin.getName() + " stopped impersonating " + target);

        Map<String, Object> m = msg("impersonating", false);
        m.put("currentUser", admin.getName());
        return Response.ok(m).build();
    }
}
