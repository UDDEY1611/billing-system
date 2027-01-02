(function () {
  'use strict';

  var themeToggle;
  var theme = window.localStorage.getItem('uh-theme')
    || window.localStorage.getItem('bizflow-landing-theme')
    || 'dark';

  function applyTheme(nextTheme, save) {
    theme = nextTheme === 'light' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', theme);

    if (themeToggle) {
      var nextLabel = theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
      themeToggle.setAttribute('aria-label', nextLabel);
      themeToggle.setAttribute('aria-pressed', String(theme === 'light'));
      themeToggle.title = nextLabel;
      themeToggle.querySelector('.auth-theme-label').textContent = theme === 'dark' ? 'Light mode' : 'Dark mode';
    }

    if (save) {
      window.localStorage.setItem('uh-theme', theme);
    }
  }

  applyTheme(theme, true);

  document.addEventListener('DOMContentLoaded', function () {
    themeToggle = document.getElementById('auth-theme-toggle');
    applyTheme(theme, false);
    if (!themeToggle) return;

    themeToggle.addEventListener('click', function () {
      applyTheme(theme === 'dark' ? 'light' : 'dark', true);
    });
  });

  window.addEventListener('storage', function (event) {
    if (event.key === 'uh-theme' || event.key === null) {
      applyTheme(event.newValue === 'light' ? 'light' : 'dark', false);
    }
  });
}());
