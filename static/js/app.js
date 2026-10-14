

/* ============================================================
   

/* ============================================================

/* ============================================================
   Simple mobile menu button + theme toggle
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  // ---------- hamburger ----------
  function ensureHamburger() {
    if (document.getElementById('mob-menu-btn')) return;
    var btn = document.createElement('button');
    btn.id = 'mob-menu-btn';
    btn.type = 'button';
    btn.innerHTML = '&#9776;';
    btn.setAttribute('aria-label', 'Menu');
    btn.addEventListener('click', function () {
      document.body.classList.toggle('mobile-sidebar-open');
    });
    document.body.appendChild(btn);

    var ov = document.createElement('div');
    ov.id = 'mob-overlay';
    ov.addEventListener('click', function () {
      document.body.classList.remove('mobile-sidebar-open');
    });
    document.body.appendChild(ov);

    // close when a sidebar link is clicked
    document.addEventListener('click', function (ev) {
      if (ev.target.closest && ev.target.closest('.sidebar a')) {
        document.body.classList.remove('mobile-sidebar-open');
      }
    });
  }
  function removeHamburger() {
    var b = document.getElementById('mob-menu-btn');
    var o = document.getElementById('mob-overlay');
    if (b) b.remove();
    if (o) o.remove();
    document.body.classList.remove('mobile-sidebar-open');
  }

  // ---------- theme toggle ----------
  var KEY = 'uh-theme';
  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(KEY, theme);
    var b = document.getElementById('mob-theme-btn');
    if (b) b.textContent = theme === 'light' ? '\uD83C\uDF19' : '\u2600\uFE0F';
  }
  function ensureThemeButton() {
    if (document.getElementById('mob-theme-btn')) return;
    var b = document.createElement('button');
    b.id = 'mob-theme-btn';
    b.type = 'button';
    b.style.cssText = 'position:fixed;top:12px;right:12px;width:44px;height:44px;' +
      'background:rgba(210,105,30,.9);color:#fff;border:none;border-radius:10px;' +
      'font-size:18px;z-index:1001;cursor:pointer;display:grid;place-items:center;' +
      'box-shadow:0 4px 12px rgba(0,0,0,.3);';
    b.addEventListener('click', function () {
      var cur = localStorage.getItem(KEY) || 'dark';
      applyTheme(cur === 'light' ? 'dark' : 'light');
    });
    document.body.appendChild(b);
  }
  function removeThemeButton() {
    var b = document.getElementById('mob-theme-btn');
    if (b) b.remove();
  }

  // ---------- sync ----------
  function sync() {
    if (isMobile()) {
      ensureHamburger();
      ensureThemeButton();
    } else {
      removeHamburger();
      removeThemeButton();
    }
  }

  // apply theme immediately
  applyTheme(localStorage.getItem(KEY) || 'dark');

  document.addEventListener('DOMContentLoaded', sync);
  window.addEventListener('resize', sync);
})();

