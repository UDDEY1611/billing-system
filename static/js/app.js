

/* ============================================================
   Mobile UX - hamburger, bottom nav, POS cart sheet
   All icons use JS unicode escapes so the file stays pure ASCII
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  var ICONS = {
    home:   '\uD83D\uDCCA',
    pos:    '\u26A1',
    orders: '\uD83D\uDCCB',
    bills:  '\uD83E\uDDFE',
    menu:   '\uD83C\uDF54'
  };

  var NAV_ITEMS = [
    { href: '/dashboard',  icon: ICONS.home,   label: 'Home' },
    { href: '/orders/pos', icon: ICONS.pos,    label: 'POS' },
    { href: '/orders/',    icon: ICONS.orders, label: 'Orders' },
    { href: '/bills/',     icon: ICONS.bills,  label: 'Bills' },
    { href: '/menu/',      icon: ICONS.menu,   label: 'Menu' }
  ];

  function ensureBottomNav() {
    if (document.getElementById('mobile-bottom-nav')) return;
    var nav = document.createElement('nav');
    nav.id = 'mobile-bottom-nav';
    var path = window.location.pathname;
    nav.innerHTML = NAV_ITEMS.map(function (it) {
      var active = (it.href === '/' && path === '/') ||
                   (it.href !== '/' && path.indexOf(it.href.replace(/\/$/, '')) === 0);
      return '<a class="tab' + (active ? ' active' : '') + '" href="' + it.href + '">'
        + '<span class="icon">' + it.icon + '</span>'
        + '<span>' + it.label + '</span>'
        + '<span class="dot"></span>'
        + '</a>';
    }).join('');
    document.body.appendChild(nav);
  }

  function removeBottomNav() {
    var n = document.getElementById('mobile-bottom-nav');
    if (n) n.remove();
  }

  function ensureHamburger() {
    if (document.getElementById('mobile-hamburger')) return;
    var btn = document.createElement('button');
    btn.id = 'mobile-hamburger';
    btn.type = 'button';
    btn.innerHTML = '&#9776;';
    btn.setAttribute('aria-label', 'Open menu');
    document.body.appendChild(btn);

    var ov = document.createElement('div');
    ov.id = 'mobile-overlay';
    document.body.appendChild(ov);

    btn.addEventListener('click', function () {
      document.body.classList.toggle('mobile-sidebar-open');
    });
    ov.addEventListener('click', function () {
      document.body.classList.remove('mobile-sidebar-open');
    });
    document.addEventListener('click', function (ev) {
      var link = ev.target.closest && ev.target.closest('.sidebar a, .nav-sidebar a, .main-sidebar a');
      if (link) document.body.classList.remove('mobile-sidebar-open');
    });
  }

  function removeHamburger() {
    var b = document.getElementById('mobile-hamburger');
    var o = document.getElementById('mobile-overlay');
    if (b) b.remove();
    if (o) o.remove();
    document.body.classList.remove('mobile-sidebar-open');
  }

  function ensureCartSheet() {
    if (window.location.pathname.indexOf('/orders/pos') === -1) return;
    if (document.getElementById('mobile-cart-bar')) return;

    var bar = document.createElement('div');
    bar.id = 'mobile-cart-bar';
    bar.innerHTML =
      '<div class="mc-left">'
        + '<span class="mc-count" id="mc-count">0</span>'
        + '<div><div>View cart</div><div class="mc-hint">Tap to open</div></div>'
      + '</div>'
      + '<div class="mc-total" id="mc-total">\u20B90.00</div>';
    document.body.appendChild(bar);

    function refresh() {
      var countEl = document.getElementById('cart-badge-count');
      var totalEl = document.getElementById('cart-total');
      var mc1 = document.getElementById('mc-count');
      var mc2 = document.getElementById('mc-total');
      if (mc1) mc1.textContent = (countEl && countEl.textContent) || '0';
      if (mc2) mc2.textContent = (totalEl && totalEl.textContent) || '\u20B90.00';
    }
    setInterval(refresh, 400);

    bar.addEventListener('click', function () {
      document.body.classList.add('cart-open');
    });

    var header = document.querySelector('.pos-cart-panel .cart-header');
    if (header) {
      var startY = null;
      header.addEventListener('touchstart', function (e) { startY = e.touches[0].clientY; }, { passive: true });
      header.addEventListener('touchmove', function (e) {
        if (startY === null) return;
        var dy = e.touches[0].clientY - startY;
        if (dy > 60) { document.body.classList.remove('cart-open'); startY = null; }
      }, { passive: true });
      header.addEventListener('touchend', function () { startY = null; });
    }
  }

  function removeCartSheet() {
    var bar = document.getElementById('mobile-cart-bar');
    if (bar) bar.remove();
    document.body.classList.remove('cart-open');
  }

  function labelTables() {
    if (!isMobile()) return;
    document.querySelectorAll('.data-table').forEach(function (table) {
      var headers = [];
      table.querySelectorAll('thead th').forEach(function (th) { headers.push(th.textContent.trim()); });
      table.querySelectorAll('tbody tr').forEach(function (tr) {
        tr.querySelectorAll('td').forEach(function (td, i) {
          if (headers[i] && !td.hasAttribute('data-label')) td.setAttribute('data-label', headers[i]);
        });
      });
    });
  }

  function sync() {
    if (isMobile()) {
      ensureHamburger();
      ensureBottomNav();
      ensureCartSheet();
    } else {
      removeHamburger();
      removeBottomNav();
      removeCartSheet();
    }
    labelTables();
  }

  document.addEventListener('DOMContentLoaded', sync);
  window.addEventListener('resize', sync);
})();

/* ============================================================
   Mobile topbar (hamburger + brand + user avatar)
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  function userInitial() {
    try {
      var u = (window.USER || {}).username || '';
      if (!u) {
        var m = document.querySelector('.sidebar a, .nav-sidebar a');
        // fallback
        return 'U';
      }
      return u.charAt(0).toUpperCase();
    } catch (e) { return 'U'; }
  }

  function ensureMobileTopbar() {
    if (document.getElementById('mobile-topbar')) return;
    var bar = document.createElement('header');
    bar.id = 'mobile-topbar';
    bar.innerHTML =
      '<div class="mt-left">'
        + '<button type="button" class="mt-menu" id="mobile-hamburger-btn" aria-label="Menu">&#9776;</button>'
        + '<div class="mt-brand">'
          + '<div class="mt-name">UH Billing</div>'
          + '<div class="mt-tag">POS System</div>'
        + '</div>'
      + '</div>'
      + '<a href="/settings/" class="mt-user" aria-label="Settings">' + userInitial() + '</a>';
    document.body.insertBefore(bar, document.body.firstChild);

    var btn = document.getElementById('mobile-hamburger-btn');
    if (btn) btn.addEventListener('click', function () {
      document.body.classList.toggle('mobile-sidebar-open');
    });

    // overlay to close drawer
    if (!document.getElementById('mobile-overlay')) {
      var ov = document.createElement('div');
      ov.id = 'mobile-overlay';
      document.body.appendChild(ov);
      ov.addEventListener('click', function () {
        document.body.classList.remove('mobile-sidebar-open');
      });
    }
  }

  function removeMobileTopbar() {
    var b = document.getElementById('mobile-topbar');
    var o = document.getElementById('mobile-overlay');
    if (b) b.remove();
    if (o) o.remove();
    document.body.classList.remove('mobile-sidebar-open');
  }

  function sync() {
    if (isMobile()) ensureMobileTopbar();
    else removeMobileTopbar();
  }

  document.addEventListener('DOMContentLoaded', sync);
  window.addEventListener('resize', sync);
})();

