// 保留浏览器原生校验、提交和重定向，服务端决定操作结果。
for (const input of document.querySelectorAll('.secret input')) {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.textContent = '显示';
  toggle.setAttribute('aria-controls', input.id);
  toggle.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    toggle.textContent = show ? '隐藏' : '显示';
  });
  input.after(toggle);
}

for (const form of document.forms) {
  const confirmField = form.elements.namedItem('confirm_password');
  if (confirmField) {
    const first = form.elements.namedItem('new_password') || form.elements.namedItem('password');
    const hint = document.createElement('small');
    hint.setAttribute('aria-live', 'polite');
    confirmField.parentElement.after(hint);
    form.addEventListener('input', () => {
      const mismatch = confirmField.value && first.value !== confirmField.value;
      hint.textContent = mismatch ? '两次输入的密码不一致' : '';
      confirmField.setCustomValidity(hint.textContent);
    });
  }

  const button = form.querySelector('[type="submit"]');
  const original = button.textContent;
  form.addEventListener('submit', event => {
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    if (button.matches('.revoke')) {
      const global = form.action.includes('/sessions/tgc/');
      const question = global ? '吊销此全局会话也会退出关联应用，确定继续？' : '确定吊销此应用会话？';
      if (!window.confirm(question)) {
        event.preventDefault();
        return;
      }
    }
    button.disabled = true;
    button.textContent = '提交中…';
    form.setAttribute('aria-busy', 'true');
  });
  window.addEventListener('pageshow', () => {
    button.disabled = false;
    button.textContent = original;
    form.removeAttribute('aria-busy');
    for (const input of form.querySelectorAll('.secret input')) {
      input.type = 'password';
      input.nextElementSibling.textContent = '显示';
    }
  });
}
