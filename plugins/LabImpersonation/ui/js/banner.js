/* Snippet on every page: shows a red banner with "Stop impersonating" while a session is impersonating. */
(function () {
  function show(st) {
    if (!st || !st.impersonating || document.getElementById('labImpBanner')) return;
    var bar = document.createElement('div');
    bar.id = 'labImpBanner';
    bar.innerHTML = '<span>&#9888; You are impersonating <b>' + LabImp.esc(st.currentUser) +
      '</b> (signed in as ' + LabImp.esc(st.originalUser) + '). Actions you take are recorded.</span>' +
      '<button type="button" id="labImpStop">Stop impersonating</button>';
    document.body.appendChild(bar);
    document.body.classList.add('labImpActive');
    document.getElementById('labImpStop').addEventListener('click', function () {
      this.disabled = true;
      LabImp.call('POST', 'labimpersonation/stop').then(function () {
        window.location.href = LabImp.ctx() + '/home.jsf';
      }).catch(function (e) { alert('Could not stop impersonating: ' + e.message); });
    });
  }
  function init() {
    if (!window.LabImp) return;
    LabImp.call('GET', 'labimpersonation/status').then(show).catch(function () {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
