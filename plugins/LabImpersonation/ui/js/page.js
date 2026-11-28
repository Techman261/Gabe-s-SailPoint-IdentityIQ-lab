/* Full-page UI: search identities and start impersonating one. */
(function () {
  function render(rows) {
    var tb = document.getElementById('labImpRows');
    if (!rows.length) { tb.innerHTML = '<tr><td colspan="5">No identities found.</td></tr>'; return; }
    tb.innerHTML = rows.map(function (r) {
      var action = r.allowed
        ? '<button type="button" data-name="' + LabImp.esc(r.name) + '">Impersonate</button>'
        : '<span class="blocked">' + LabImp.esc(r.blockedReason) + '</span>';
      return '<tr><td>' + LabImp.esc(r.displayName) + '<br><small>' + LabImp.esc(r.name) + '</small></td><td>' +
        LabImp.esc(r.email) + '</td><td>' + LabImp.esc(r.department) + '</td><td>' + LabImp.esc(r.manager) +
        '</td><td>' + action + '</td></tr>';
    }).join('');
  }
  function search() {
    var q = document.getElementById('labImpQ').value;
    document.getElementById('labImpErr').textContent = '';
    LabImp.call('GET', 'labimpersonation/identities?q=' + encodeURIComponent(q)).then(render)
      .catch(function (e) { document.getElementById('labImpErr').textContent = e.message; });
  }
  function init() {
    var page = document.getElementById('labImpPage');
    if (!page) return;
    document.getElementById('labImpGo').addEventListener('click', search);
    document.getElementById('labImpQ').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); search(); } });
    document.getElementById('labImpRows').addEventListener('click', function (e) {
      var name = e.target.getAttribute && e.target.getAttribute('data-name');
      if (!name) return;
      if (!confirm('Impersonate ' + name + '? You will see IdentityIQ as this user until you stop.')) return;
      e.target.disabled = true;
      LabImp.call('POST', 'labimpersonation/start/' + encodeURIComponent(name)).then(function () {
        window.location.href = LabImp.ctx() + '/home.jsf';
      }).catch(function (err) {
        e.target.disabled = false;
        document.getElementById('labImpErr').textContent = err.message;
      });
    });
    search();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
