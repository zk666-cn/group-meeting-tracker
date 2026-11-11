document.querySelectorAll('form[data-confirm]').forEach(form => {
  form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
document.querySelectorAll('form').forEach(form => {
  form.addEventListener('submit', event => {
    if (event.defaultPrevented) return;
    // Keep submit-button names/values intact; only prevent repeated requests.
    if (form.dataset.submitting === 'yes') { event.preventDefault(); return; }
    form.dataset.submitting = 'yes';
    form.setAttribute('aria-busy', 'true');
  });
});
window.addEventListener('pageshow', () => {
  document.querySelectorAll('form').forEach(form => {
    delete form.dataset.submitting;
    form.removeAttribute('aria-busy');
  });
});

// Section links retain the current location in the workspace navigation.
function updateWorkspaceNavigation() {
  const links = [...document.querySelectorAll('.sidebar nav a')];
  if (!links.length || location.pathname !== new URL(links[0].href).pathname) return;
  links.forEach(link => {
    const target = new URL(link.href);
    const current = target.pathname === location.pathname && target.hash === location.hash;
    link.classList.toggle('active', current);
    if (current) link.setAttribute('aria-current', location.hash ? 'location' : 'page');
    else link.removeAttribute('aria-current');
  });
}
window.addEventListener('hashchange', updateWorkspaceNavigation);
window.addEventListener('pageshow', updateWorkspaceNavigation);
