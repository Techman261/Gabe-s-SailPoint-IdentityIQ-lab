/* Shared helpers for the Lab Impersonation plugin. */
var LabImp = window.LabImp || (function () {
  function ctx() {
    if (window.SailPoint && SailPoint.CONTEXT_PATH) return SailPoint.CONTEXT_PATH;
    var m = window.location.pathname.match(/^\/[^\/]+/);
    return m ? m[0] : '/identityiq';
  }
  function restUrl(path) {
    // Built directly: PluginHelper.getPluginRestUrl() runs encodeURI() again, which double-encodes
    // names that were already escaped with encodeURIComponent (e.g. "Brian%20Chen").
    return ctx() + '/plugin/rest/' + path;
  }
  function csrf() {
    if (window.PluginHelper && PluginHelper.getCsrfToken) return PluginHelper.getCsrfToken();
    var m = document.cookie.match(/(?:^|;\s*)CSRF-TOKEN=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }
  function call(method, path) {
    return fetch(restUrl(path), {
      method: method,
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json', 'Content-Type': 'application/json', 'X-XSRF-TOKEN': csrf() }
    }).then(function (r) {
      return r.text().then(function (t) {
        var body = {};
        try { body = t ? JSON.parse(t) : {}; } catch (e) { body = { error: t }; }
        if (!r.ok) throw new Error(body.error || ('HTTP ' + r.status));
        return body;
      });
    });
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  return { ctx: ctx, call: call, esc: esc };
})();
window.LabImp = LabImp;
