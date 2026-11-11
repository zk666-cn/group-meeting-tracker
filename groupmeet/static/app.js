function showFormError(form, message, loginUrl) {
  let box = form.querySelector('.form-feedback');
  if (!box) {
    box = document.createElement('div');
    box.className = 'notice error form-feedback';
    box.setAttribute('role', 'alert');
    form.prepend(box);
  }
  box.textContent = message;
  if (loginUrl) {
    const target = new URL(loginUrl, location.href);
    if (target.origin === location.origin) {
      const link = document.createElement('a');
      link.href = target.href;
      link.target = '_blank';
      link.rel = 'noopener';
      link.textContent = '打开登录页';
      box.append(link);
    }
  }
  box.scrollIntoView({ block: 'center' });
}

document.querySelectorAll('form').forEach(form => {
  // Native authentication submits let browser password managers detect login.
  if (form.method.toLowerCase() !== 'post' || form.hasAttribute('data-native')) return;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (form.dataset.submitting === 'yes') return;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) return;
    const data = new FormData(form);
    if (event.submitter?.name) data.append(event.submitter.name, event.submitter.value);
    const buttons = [...form.querySelectorAll('button[type="submit"], button:not([type]), input[type="submit"]')];
    const states = buttons.map(button => button.disabled);
    form.dataset.submitting = 'yes';
    form.setAttribute('aria-busy', 'true');
    buttons.forEach(button => { button.disabled = true; });
    try {
      // A field/button named "action" shadows form.action on task forms.
      const target = new URL(form.getAttribute('action') || location.href, document.baseURI);
      const response = await fetch(target.href, {
        method: 'POST', body: data, credentials: 'same-origin',
        headers: { 'X-Form-Submit': 'fetch' },
      });
      if (response.headers.get('content-type')?.includes('application/json')) {
        const result = await response.json();
        if (response.ok && result.redirect) {
          const target = new URL(result.redirect, location.href);
          if (target.origin !== location.origin) throw new Error('Unexpected redirect');
          location.assign(target.href);
          return;
        }
        showFormError(form, result.error || '提交未完成，已填写的内容仍保留。', result.login_url);
      } else if (response.ok && response.redirected) {
        location.assign(response.url);
      } else {
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        const token = page.querySelector('meta[name="csrf-token"]')?.content;
        const current = form.querySelector('input[name="csrf_token"]')?.value;
        if (token) {
          document.querySelectorAll('input[name="csrf_token"]').forEach(input => { input.value = token; });
          const meta = document.querySelector('meta[name="csrf-token"]');
          if (meta) meta.content = token;
        }
        const message = response.status === 400 && token && token !== current
          ? '页面校验已更新，已填写内容保留，请再次提交。'
          : page.querySelector('.error-card .lead, .notice.error')?.textContent?.trim()
            || '提交未完成，已填写的内容仍保留，请检查后重试。';
        showFormError(form, message);
      }
    } catch (error) {
      showFormError(form, '连接异常，暂未确认提交结果。已填写内容仍保留，请核对记录后再决定是否重试。');
    } finally {
      delete form.dataset.submitting;
      form.removeAttribute('aria-busy');
      buttons.forEach((button, index) => { button.disabled = states[index]; });
    }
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
