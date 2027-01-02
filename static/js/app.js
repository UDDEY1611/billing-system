/* ==========================================================================
   UH Billing System ΓÇö Core UI Controller (Mobile Drawer, Icons, Tables, Toasts)
   ========================================================================== */
(function () {
  'use strict';

  /* ---- Lucide Icons Helper ---- */
  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      try {
        window.lucide.createIcons();
      } catch (e) { /* ignore */ }
    }
  }
  window.refreshIcons = refreshIcons;

  /* ---- Mobile Sidebar Drawer ---- */
  function openSidebar() {
    document.body.classList.add('mobile-sidebar-open');
    document.body.style.overflow = 'hidden';
  }
  function closeSidebar() {
    document.body.classList.remove('mobile-sidebar-open');
    document.body.style.overflow = '';
  }
  window.openMobileSidebar = openSidebar;
  window.closeMobileSidebar = closeSidebar;

  function initNavigation() {
    var path = window.location.pathname;

    // Highlight active sidebar & bottom nav links
    document.querySelectorAll('.sidebar .nav-item a, .mobile-bottom-nav a').forEach(function (a) {
      var href = a.getAttribute('href');
      if (!href) return;
      var cleanHref = href.replace(/\/$/, '') || '/';
      var cleanPath = path.replace(/\/$/, '') || '/';
      var isMatch = (cleanPath === cleanHref) ||
        (cleanHref !== '/' && cleanHref !== '/orders' && cleanPath.indexOf(cleanHref + '/') === 0);
      if (href === '/orders/' && (cleanPath === '/orders' || /^\/orders\/\d+/.test(cleanPath))) {
        isMatch = true;
      }
      if (isMatch) {
        a.classList.add('active');
        a.setAttribute('aria-current', 'page');
      }
    });

    // Backdrop click closes drawer
    var backdrop = document.getElementById('sidebar-backdrop');
    if (!backdrop) {
      backdrop = document.createElement('div');
      backdrop.id = 'sidebar-backdrop';
      document.body.appendChild(backdrop);
    }
    backdrop.addEventListener('click', closeSidebar);

    // Menu toggle buttons
    document.querySelectorAll('[data-toggle-sidebar], .mobile-menu-toggle').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        if (document.body.classList.contains('mobile-sidebar-open')) {
          closeSidebar();
        } else {
          openSidebar();
        }
      });
    });

    // Close button inside sidebar
    document.querySelectorAll('[data-close-sidebar]').forEach(function (btn) {
      btn.addEventListener('click', closeSidebar);
    });

    // Escape key closes drawer or open modals
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        closeSidebar();
      }
    });
  }

  /* ---- Live Clock ---- */
  function initClock() {
    var clockEl = document.getElementById('clock-display');
    if (!clockEl) return;
    function tick() {
      try {
        clockEl.textContent = new Date().toLocaleTimeString('en-IN', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: true
        });
      } catch (e) {
        clockEl.textContent = new Date().toLocaleTimeString();
      }
    }
    tick();
    setInterval(tick, 1000);
  }

  /* ---- Responsive Table Card Labels ---- */
  function applyResponsiveTableLabels(root) {
    var container = root || document;
    container.querySelectorAll('table.data-table').forEach(function (table) {
      var headers = Array.from(table.querySelectorAll('thead th')).map(function (th) {
        return th.textContent.trim();
      });
      if (!headers.length) return;
      table.querySelectorAll('tbody tr').forEach(function (tr) {
        var cells = tr.querySelectorAll('td');
        if (cells.length === 1 && cells[0].hasAttribute('colspan')) return;
        cells.forEach(function (td, idx) {
          if (!td.hasAttribute('data-label') && headers[idx]) {
            td.setAttribute('data-label', headers[idx]);
          }
        });
      });
    });
  }
  window.applyResponsiveTableLabels = applyResponsiveTableLabels;

  /* ---- Global Toast Helper ---- */
  if (typeof window.showToast !== 'function') {
    window.showToast = function (message, type) {
      var container = document.getElementById('toast-container');
      if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        document.body.appendChild(container);
      }
      var toast = document.createElement('div');
      var t = type || 'info';
      toast.className = 'toast-item toast-' + t;
      toast.setAttribute('role', 'status');
      toast.textContent = message;
      container.appendChild(toast);
      setTimeout(function () {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.25s ease';
        setTimeout(function () { toast.remove(); }, 250);
      }, 3200);
    };
  }

  /* ---- Global Modal Helpers ---- */
  if (typeof window.openModal !== 'function') {
    window.openModal = function (id) {
      var el = document.getElementById(id);
      if (el) {
        el.classList.add('active');
        el.style.display = 'flex';
      }
    };
  }
  if (typeof window.closeModal !== 'function') {
    window.closeModal = function (id) {
      var el = document.getElementById(id);
      if (el) {
        el.classList.remove('active', 'open', 'show');
        el.style.display = '';
      }
    };
  }

  /* ---- Global Navbar Search Filter (Fallback for list pages) ---- */
  function initGlobalSearch() {
    var searchInput = document.getElementById('global-search');
    if (!searchInput) return;
    searchInput.addEventListener('input', function () {
      var q = searchInput.value.trim().toLowerCase();
      var rows = document.querySelectorAll('table.data-table tbody tr');
      if (!rows.length) return;
      rows.forEach(function (tr) {
        if (tr.querySelector('td[colspan]')) return;
        var text = tr.textContent.toLowerCase();
        tr.style.display = !q || text.indexOf(q) !== -1 ? '' : 'none';
      });
    });
  }

  /* ---- Init ---- */
  document.addEventListener('DOMContentLoaded', function () {
    initClock();
    applyResponsiveTableLabels();
    initGlobalSearch();
    refreshIcons();

    // Observe dynamic table updates (e.g. JS-rendered rows)
    var observer = new MutationObserver(function (mutations) {
      var shouldUpdate = false;
      for (var i = 0; i < mutations.length; i++) {
        if (mutations[i].addedNodes && mutations[i].addedNodes.length) {
          shouldUpdate = true;
          break;
        }
      }
      if (shouldUpdate) {
        applyResponsiveTableLabels();
      }
    });
    document.querySelectorAll('table.data-table tbody').forEach(function (tbody) {
      observer.observe(tbody, { childList: true });
    });
  });
})();

/* ============================================================
   

/* ============================================================

/* ============================================================

/* ============================================================
   Mobile drawer ΓÇö every style set INLINE so no CSS can override
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  // Read the server-rendered navigation so mobile follows the signed-in role.
  var ITEMS = [];

  /* ---- helpers ---- */
  function el(tag, styles, html) {
    var e = document.createElement(tag);
    if (styles) e.setAttribute('style', styles);
    if (html !== undefined) e.innerHTML = html;
    return e;
  }
  function isActive(href) {
    var p = window.location.pathname;
    var base = href.replace(/\/$/, '');
    return p === href || p === base || p.indexOf(base + '/') === 0;
  }

  /* ---- theme ---- */
  function getTheme() {
    return localStorage.getItem('uh-theme')
      || localStorage.getItem('bizflow-landing-theme')
      || 'dark';
  }
  function setTheme(t, persist) {
    t = t === 'light' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', t);
    if (persist !== false) localStorage.setItem('uh-theme', t);
    var b = document.getElementById('uh-theme-btn');
    if (b) {
      var label = t === 'light' ? 'Switch to dark theme' : 'Switch to light theme';
      b.innerHTML = t === 'light' ? '\uD83C\uDF19' : '\u2600\uFE0F';
      b.setAttribute('aria-label', label);
      b.title = label;
    }
  }
  setTheme(getTheme());
  window.addEventListener('storage', function (event) {
    if (event.key === 'uh-theme' || event.key === null) {
      setTheme(event.newValue === 'light' ? 'light' : 'dark', false);
    }
  });

  /* ---- build drawer ---- */
  function buildDrawer() {
    if (document.getElementById('uh-drawer')) return;

    ITEMS = [];
    var sourceSidebar = document.querySelector('.sidebar');
    if (sourceSidebar) {
      sourceSidebar.querySelectorAll('.nav-section-title').forEach(function (title) {
        var list = title.nextElementSibling;
        if (!list || !list.matches('.nav-menu')) return;
        var links = [];
        list.querySelectorAll('a[href]').forEach(function (anchor) {
          var spans = anchor.querySelectorAll('span');
          links.push({
            href: anchor.getAttribute('href'),
            icon: spans.length ? spans[0].textContent.trim() : '',
            label: spans.length > 1 ? spans[1].textContent.trim() : anchor.textContent.trim()
          });
        });
        if (links.length) ITEMS.push({ section: title.textContent.trim(), links: links });
      });
    }

    var drawer = el('aside', [
      'position:fixed', 'top:0', 'left:0', 'bottom:0',
      'width:280px', 'max-width:84vw',
      'background:#0f172a',
      'color:#e6ecf4',
      'z-index:2000',
      'transform:translateX(-100%)',
      'transition:transform .25s ease',
      'overflow-y:auto',
      'padding:0 0 24px 0',
      'box-shadow:4px 0 40px rgba(0,0,0,.5)',
      'font-family:inherit'
    ].join(';'));
    drawer.id = 'uh-drawer';
    drawer.setAttribute('role', 'dialog');
    drawer.setAttribute('aria-label', 'Main navigation');
    drawer.setAttribute('aria-modal', 'true');
    drawer.setAttribute('aria-hidden', 'true');

    // -------- header --------
    var head = el('div', 'display:flex;align-items:center;gap:12px;padding:20px 18px 16px;border-bottom:1px solid rgba(255,255,255,.08);');
    head.innerHTML =
      '<img src="/static/images/bizflow-logo.png" alt="Bizflow logo" style="width:54px;height:44px;object-fit:contain;border-radius:8px;flex-shrink:0;">'
      + '<div style="display:flex;flex-direction:column;flex:1;min-width:0;">'
        + '<div style="font-size:15px;font-weight:800;color:#ffffff;line-height:1.15;">Bizflow</div>'
        + '<div style="font-size:11px;color:rgba(255,255,255,.55);">POS &amp; Billing</div>'
      + '</div>'
      + '<button id="uh-drawer-close" type="button" style="width:34px;height:34px;border:none;background:rgba(255,255,255,.08);color:#fff;border-radius:8px;cursor:pointer;font-size:16px;display:grid;place-items:center;">&#10005;</button>';
    drawer.appendChild(head);
    head.querySelector('#uh-drawer-close').setAttribute('aria-label', 'Close menu');
    head.querySelector('#uh-drawer-close').addEventListener('click', closeDrawer);

    // Only show the POS shortcut when the server-rendered role permits it.
    var posSource = sourceSidebar && sourceSidebar.querySelector('.sidebar-pos-btn');
    if (posSource) {
      var posBtn = el('a',
        'display:flex;align-items:center;justify-content:center;gap:8px;' +
        'margin:16px 16px 12px;padding:14px 16px;' +
        'background:linear-gradient(135deg,#d2691e,#b85614);' +
        'color:#ffffff;text-decoration:none;border-radius:12px;' +
        'font-size:15px;font-weight:800;' +
        'box-shadow:0 6px 18px rgba(210,105,30,.4);'
      );
      posBtn.href = posSource.getAttribute('href');
      posBtn.innerHTML = '<span style="font-size:18px;">\u26A1</span><span>' + posSource.textContent.trim() + '</span>';
      drawer.appendChild(posBtn);
    }

    // -------- nav sections --------
    ITEMS.forEach(function (group) {
      var title = el('div',
        'padding:14px 22px 6px;font-size:10.5px;letter-spacing:1.5px;' +
        'text-transform:uppercase;font-weight:800;color:rgba(255,255,255,.45);'
      );
      title.textContent = group.section;
      drawer.appendChild(title);

      var ul = el('ul', 'list-style:none;margin:0 10px;padding:0;');
      group.links.forEach(function (link) {
        var li = el('li', 'margin:2px 0;');
        var active = isActive(link.href);
        var a = el('a',
          'display:flex;align-items:center;gap:14px;' +
          'padding:12px 14px;border-radius:10px;' +
          'color:' + (active ? '#f3b06e' : '#e6ecf4') + ';' +
          'text-decoration:none;font-size:14.5px;font-weight:600;' +
          'min-height:46px;box-sizing:border-box;' +
          (active ? 'background:rgba(210,105,30,.18);' : '')
        );
        a.href = link.href;
        a.innerHTML =
          '<span style="display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;font-size:18px;flex-shrink:0;">' + link.icon + '</span>'
          + '<span style="flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + link.label + '</span>'
          + '<span style="font-size:20px;color:rgba(255,255,255,.35);">\u203A</span>';
        li.appendChild(a);
        ul.appendChild(li);
      });
      drawer.appendChild(ul);
    });

    // -------- footer --------
    var username = 'Cashier';
    var role = 'Staff';
    try {
      var nameEl = document.querySelector('.sidebar .user-name');
      if (nameEl && nameEl.textContent) username = nameEl.textContent.trim();
      var roleEl = document.querySelector('.sidebar .user-role');
      if (roleEl && roleEl.textContent) role = roleEl.textContent.trim();
    } catch (e) {}

    function esc(v) {
      var d = document.createElement('div');
      d.textContent = v == null ? '' : String(v);
      return d.innerHTML;
    }

    var foot = el('div', 'margin-top:18px;padding:16px 18px 0;border-top:1px solid rgba(255,255,255,.08);');
    foot.innerHTML =
      '<div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;">'
        + '<div style="width:42px;height:42px;border-radius:50%;background:linear-gradient(135deg,#d2691e,#b85614);display:grid;place-items:center;color:#fff;font-weight:800;font-size:16px;flex-shrink:0;">' + esc(username.charAt(0).toUpperCase()) + '</div>'
        + '<div style="display:flex;flex-direction:column;">'
          + '<div style="font-size:14px;font-weight:700;color:#ffffff;">' + esc(username) + '</div>'
          + '<div style="font-size:11.5px;color:rgba(255,255,255,.55);text-transform:capitalize;">' + esc(role) + '</div>'
        + '</div>'
      + '</div>'
      + '<a href="/logout" style="display:flex;align-items:center;gap:8px;justify-content:center;padding:12px 14px;background:rgba(239,68,68,.15);border:1px solid rgba(239,68,68,.4);color:#fca5a5;border-radius:10px;text-decoration:none;font-size:14px;font-weight:700;">\uD83D\uDEAA Log out</a>';
    drawer.appendChild(foot);

    document.body.appendChild(drawer);
  }

  /* ---- overlay ---- */
  function buildOverlay() {
    if (document.getElementById('uh-overlay')) return;
    var ov = el('div',
      'position:fixed;inset:0;background:rgba(0,0,0,.6);' +
      'z-index:1999;display:none;');
    ov.id = 'uh-overlay';
    ov.addEventListener('click', closeDrawer);
    document.body.appendChild(ov);
  }

  /* ---- open / close ---- */
  function openDrawer() {
    var d = document.getElementById('uh-drawer');
    var o = document.getElementById('uh-overlay');
    if (d) {
      d.style.transform = 'translateX(0)';
      d.setAttribute('aria-hidden', 'false');
      d.inert = false;
      var close = d.querySelector('#uh-drawer-close');
      if (close) close.focus();
    }
    if (o) o.style.display = 'block';
    document.body.style.overflow = 'hidden';
  }
  function closeDrawer() {
    var d = document.getElementById('uh-drawer');
    var o = document.getElementById('uh-overlay');
    if (d) {
      d.style.transform = 'translateX(-100%)';
      d.setAttribute('aria-hidden', 'true');
      d.inert = true;
    }
    if (o) o.style.display = 'none';
    document.body.style.removeProperty('overflow');
    var menu = document.getElementById('uh-menu-btn');
    if (menu) menu.focus();
  }
  window.uhOpenDrawer = openDrawer;
  window.uhCloseDrawer = closeDrawer;

  /* ---- mobile navigation controls ---- */
  function buildHamburger() {
    if (document.getElementById('uh-menu-btn')) return;
    var b = el('button',
      'width:42px;height:42px;flex:0 0 42px;' +
      'background:linear-gradient(135deg,#d2691e,#b85614);' +
      'color:#fff;border:none;border-radius:12px;' +
      'font-size:22px;cursor:pointer;' +
      'display:grid;place-items:center;' +
      'box-shadow:0 4px 12px rgba(0,0,0,.25);'
    );
    b.id = 'uh-menu-btn';
    b.type = 'button';
    b.innerHTML = '&#9776;';
    b.setAttribute('aria-label', 'Open menu');
    b.addEventListener('click', function (e) {
      e.stopPropagation();
      openDrawer();
    });
    var left = document.querySelector('.top-navbar .navbar-left');
    if (left) left.insertBefore(b, left.firstChild);
    else document.body.appendChild(b);
  }

  /* ---- theme button (top-right, floating) ---- */
  function buildThemeButton() {
    if (document.getElementById('uh-theme-btn')) return;
    var b = el('button',
      'width:38px;height:38px;flex:0 0 38px;' +
      'background:linear-gradient(135deg,#d2691e,#b85614);' +
      'color:#fff;border:none;border-radius:12px;' +
      'font-size:19px;cursor:pointer;' +
      'display:grid;place-items:center;' +
      'box-shadow:0 4px 12px rgba(0,0,0,.25);'
    );
    b.id = 'uh-theme-btn';
    b.type = 'button';
    b.setAttribute('aria-label', getTheme() === 'light' ? 'Switch to dark theme' : 'Switch to light theme');
    b.title = b.getAttribute('aria-label');
    b.addEventListener('click', function () {
      setTheme(getTheme() === 'light' ? 'dark' : 'light');
    });
    var right = document.querySelector('.top-navbar .navbar-right');
    if (right) right.appendChild(b);
    else document.body.appendChild(b);
    b.innerHTML = getTheme() === 'light' ? '\uD83C\uDF19' : '\u2600\uFE0F';
  }

  function removeAll() {
    ['uh-drawer','uh-overlay','uh-menu-btn','uh-theme-btn'].forEach(function (id) {
      var e = document.getElementById(id);
      if (e) e.remove();
    });
  }

  function sync() {
    if (isMobile()) {
      // Public pages have no role-aware navigation drawer.
      if (!document.querySelector('.sidebar')) return;
      buildDrawer();
      buildOverlay();
      buildHamburger();
      buildThemeButton();
      var drawer = document.getElementById('uh-drawer');
      if (drawer && drawer.getAttribute('aria-hidden') === 'true') drawer.inert = true;
      // hide the desktop sidebar entirely
      var sb = document.querySelector('.sidebar');
      if (sb) sb.style.display = 'none';
    } else {
      closeDrawer();
      removeAll();
      var sb = document.querySelector('.sidebar');
      if (sb) sb.style.removeProperty('display');
    }
  }

  document.addEventListener('DOMContentLoaded', sync);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && document.getElementById('uh-overlay') && document.getElementById('uh-overlay').style.display === 'block') closeDrawer();
  });
  window.addEventListener('resize', sync);
  window.addEventListener('load', sync);
})();
