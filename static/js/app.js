

/* ============================================================
   

/* ============================================================

/* ============================================================
   UH Billing System — Mobile application shell (v2)
   Builds the drawer / top bar / bottom nav from scratch with
   unique .mob-* class names so desktop CSS can't hide them.
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  var NAV = [
    { section: 'MAIN OPERATIONS', items: [
      { href: '/dashboard',  icon: '\uD83D\uDCCA', label: 'Dashboard' },
      { href: '/orders/',    icon: '\uD83D\uDCCB', label: 'Orders' },
      { href: '/bills/',     icon: '\uD83E\uDDFE', label: 'Bills & Receipts' },
      { href: '/payments/',  icon: '\uD83D\uDCB3', label: 'Payments' },
      { href: '/tables/',    icon: '\uD83E\uDE91', label: 'Dining Tables' }
    ]},
    { section: 'MANAGEMENT', items: [
      { href: '/menu/',       icon: '\uD83C\uDF54', label: 'Menu Items' },
      { href: '/categories/', icon: '\uD83C\uDFF7\uFE0F', label: 'Categories' },
      { href: '/customers/',  icon: '\uD83D\uDC65', label: 'Customers' },
      { href: '/inventory/',  icon: '\uD83D\uDCE6', label: 'Inventory & Stock' },
      { href: '/reports/',    icon: '\uD83D\uDCC8', label: 'Sales Reports' },
      { href: '/settings/',   icon: '\u2699\uFE0F', label: 'Settings' }
    ]}
  ];

  var TABS = [
    { href: '/dashboard',  icon: '\uD83D\uDCCA', label: 'Home' },
    { href: '/orders/pos', icon: '\u26A1',        label: 'POS' },
    { href: '/orders/',    icon: '\uD83D\uDCCB', label: 'Orders' },
    { href: '/bills/',     icon: '\uD83E\uDDFE', label: 'Bills' },
    { href: '/menu/',      icon: '\uD83C\uDF54', label: 'Menu' }
  ];

  function currentPath() { return window.location.pathname || '/'; }

  function isActive(href) {
    var p = currentPath();
    var base = href.replace(/\/$/, '');
    return p === href || p.indexOf(base + '/') === 0 || p === base;
  }

  /* ---------- Drawer ---------- */
  function buildDrawer() {
    if (document.getElementById('mob-drawer')) return;

    var html = '<div class="mob-drawer-head">'
      + '<div class="mob-drawer-logo">SC</div>'
      + '<div class="mob-drawer-brand">'
        + '<div class="mob-drawer-name">UH Billing System</div>'
        + '<div class="mob-drawer-tag">POS &amp; Billing</div>'
      + '</div>'
      + '<button class="mob-drawer-close" id="mob-drawer-close" aria-label="Close">&#10005;</button>'
      + '</div>';

    html += '<a href="/orders/pos" class="mob-drawer-pos">'
      + '<span class="mob-drawer-pos-icon">\u26A1</span>'
      + '<span>Open POS Terminal</span>'
      + '</a>';

    NAV.forEach(function (group) {
      html += '<div class="mob-drawer-section">' + group.section + '</div>';
      html += '<ul class="mob-drawer-menu">';
      group.items.forEach(function (it) {
        var cls = isActive(it.href) ? ' class="active"' : '';
        html += '<li' + cls + '>'
          + '<a href="' + it.href + '">'
            + '<span class="mob-drawer-icon">' + it.icon + '</span>'
            + '<span class="mob-drawer-label">' + it.label + '</span>'
            + '<span class="mob-drawer-chev">\u203A</span>'
          + '</a>'
        + '</li>';
      });
      html += '</ul>';
    });

    // footer — user + logout
    var username = 'Cashier';
    var role = 'Staff';
    try {
      var badge = document.querySelector('.sidebar .user-name');
      if (badge && badge.textContent) username = badge.textContent.trim();
      var roleEl = document.querySelector('.sidebar .user-role');
      if (roleEl && roleEl.textContent) role = roleEl.textContent.trim();
    } catch (e) {}

    html += '<div class="mob-drawer-foot">'
      + '<div class="mob-drawer-user">'
        + '<div class="mob-drawer-avatar">' + username.charAt(0).toUpperCase() + '</div>'
        + '<div>'
          + '<div class="mob-drawer-user-name">' + username + '</div>'
          + '<div class="mob-drawer-user-role">' + role + '</div>'
        + '</div>'
      + '</div>'
      + '<a href="/logout" class="mob-drawer-logout">\uD83D\uDEAA Log out</a>'
      + '</div>';

    var drawer = document.createElement('aside');
    drawer.id = 'mob-drawer';
    drawer.className = 'mob-drawer';
    drawer.innerHTML = html;
    document.body.appendChild(drawer);

    document.getElementById('mob-drawer-close').addEventListener('click', closeDrawer);
  }

  function openDrawer() {
    document.body.classList.add('mob-drawer-open');
  }
  function closeDrawer() {
    document.body.classList.remove('mob-drawer-open');
  }

  /* ---------- Top bar ---------- */
  function buildTopbar() {
    if (document.getElementById('mob-topbar')) return;
    var bar = document.createElement('header');
    bar.id = 'mob-topbar';
    bar.className = 'mob-topbar';
    bar.innerHTML =
      '<button class="mob-topbar-menu" id="mob-menu-btn" aria-label="Menu">&#9776;</button>'
      + '<div class="mob-topbar-brand">'
        + '<div class="mob-topbar-title">UH Billing</div>'
        + '<div class="mob-topbar-sub">POS System</div>'
      + '</div>'
      + '<a href="/settings/" class="mob-topbar-user" aria-label="Settings">'
        + (function () {
            var n = 'U';
            try {
              var el = document.querySelector('.sidebar .user-name');
              if (el && el.textContent) n = el.textContent.trim().charAt(0).toUpperCase();
            } catch (e) {}
            return n;
          })()
      + '</a>';
    document.body.insertBefore(bar, document.body.firstChild);

    document.getElementById('mob-menu-btn').addEventListener('click', function (e) {
      e.stopPropagation();
      openDrawer();
    });
  }

  /* ---------- Overlay ---------- */
  function buildOverlay() {
    if (document.getElementById('mob-overlay')) return;
    var ov = document.createElement('div');
    ov.id = 'mob-overlay';
    ov.className = 'mob-overlay';
    ov.addEventListener('click', closeDrawer);
    document.body.appendChild(ov);
  }

  /* ---------- Bottom nav ---------- */
  function buildBottomNav() {
    if (document.getElementById('mob-bottom-nav')) return;
    var nav = document.createElement('nav');
    nav.id = 'mob-bottom-nav';
    nav.className = 'mob-bottom-nav';
    nav.innerHTML = TABS.map(function (t) {
      var active = isActive(t.href) ? ' active' : '';
      return '<a href="' + t.href + '" class="mob-tab' + active + '">'
        + '<span class="mob-tab-icon">' + t.icon + '</span>'
        + '<span class="mob-tab-label">' + t.label + '</span>'
      + '</a>';
    }).join('');
    document.body.appendChild(nav);
  }

  /* ---------- Quick actions grid on dashboard ---------- */
  function buildQuickActions() {
    if (currentPath() !== '/dashboard') return;
    if (document.getElementById('mob-quick-actions')) return;
    var anchor = document.querySelector('.welcome-banner') ||
                 document.querySelector('.content-body');
    if (!anchor) return;

    var tiles = [
      { href: '/orders/pos',  icon: '\u26A1',             label: 'POS' },
      { href: '/menu/',       icon: '\uD83C\uDF54',       label: 'Menu' },
      { href: '/categories/', icon: '\uD83C\uDFF7\uFE0F', label: 'Categories' },
      { href: '/tables/',     icon: '\uD83E\uDE91',       label: 'Tables' },
      { href: '/customers/',  icon: '\uD83D\uDC65',       label: 'Customers' },
      { href: '/inventory/',  icon: '\uD83D\uDCE6',       label: 'Inventory' },
      { href: '/payments/',   icon: '\uD83D\uDCB3',       label: 'Payments' },
      { href: '/reports/',    icon: '\uD83D\uDCC8',       label: 'Reports' },
      { href: '/settings/',   icon: '\u2699\uFE0F',       label: 'Settings' }
    ];
    var g = document.createElement('div');
    g.id = 'mob-quick-actions';
    g.className = 'mob-quick-actions';
    g.innerHTML = tiles.map(function (t) {
      return '<a href="' + t.href + '">'
        + '<span class="mob-qa-icon">' + t.icon + '</span>'
        + '<span class="mob-qa-label">' + t.label + '</span>'
      + '</a>';
    }).join('');
    anchor.parentNode.insertBefore(g, anchor.nextSibling);
  }

  /* ---------- Header hide on desktop, show on mobile ---------- */
  function sync() {
    if (isMobile()) {
      buildTopbar();
      buildOverlay();
      buildDrawer();
      buildBottomNav();
      buildQuickActions();
      // hide the desktop sidebar entirely
      var sb = document.querySelector('.sidebar');
      if (sb) sb.style.display = 'none';
    } else {
      document.body.classList.remove('mob-drawer-open');
      var ids = ['mob-topbar', 'mob-overlay', 'mob-drawer', 'mob-bottom-nav', 'mob-quick-actions'];
      ids.forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.remove();
      });
      var sb = document.querySelector('.sidebar');
      if (sb) sb.style.removeProperty('display');
    }
  }

  document.addEventListener('DOMContentLoaded', sync);
  window.addEventListener('resize', sync);
  // handle navigation between pages that may preserve the DOM
  window.addEventListener('load', sync);
})();

/* ============================================================
   Light / Dark theme toggle
   ============================================================ */
(function () {
  var KEY = 'uh-theme';
  var ICON_SUN  = '\u2600\uFE0F'; // ☀️
  var ICON_MOON = '\uD83C\uDF19'; // 🌙

  function apply(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem(KEY, theme);
    // update all toggle buttons
    document.querySelectorAll('#theme-toggle').forEach(function (b) {
      b.textContent = theme === 'light' ? ICON_MOON : ICON_SUN;
      b.setAttribute('title', theme === 'light' ? 'Switch to dark' : 'Switch to light');
      b.setAttribute('aria-label', b.getAttribute('title'));
    });
  }

  function current() {
    return localStorage.getItem(KEY) || 'dark';
  }

  function toggle() {
    apply(current() === 'light' ? 'dark' : 'light');
  }

  function makeButton() {
    var b = document.createElement('button');
    b.id = 'theme-toggle';
    b.type = 'button';
    b.addEventListener('click', toggle);
    return b;
  }

  function ensureButtons() {
    // Mobile topbar — insert before the user avatar
    var mobUser = document.querySelector('#mob-topbar .mob-topbar-user');
    if (mobUser && !document.querySelector('#mob-topbar #theme-toggle')) {
      var mb = makeButton();
      mobUser.parentNode.insertBefore(mb, mobUser);
      mb.style.marginRight = '8px';
    }
    // Desktop navbar — insert before the notif buttons
    var deskRight = document.querySelector('.top-navbar .navbar-right, .navbar-right');
    if (deskRight && !deskRight.querySelector('#theme-toggle')) {
      var db = makeButton();
      deskRight.insertBefore(db, deskRight.firstChild);
    }
  }

  // Apply immediately (avoid flash of wrong theme)
  apply(current());

  document.addEventListener('DOMContentLoaded', function () {
    ensureButtons();
    // the mobile shell rebuilds the topbar on resize, so re-check periodically
    setInterval(ensureButtons, 800);
  });
  window.addEventListener('resize', ensureButtons);
})();

