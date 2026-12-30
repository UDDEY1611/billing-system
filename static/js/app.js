/* ==========================================================================
   UH Billing System — Core UI Controller (Mobile Drawer, Icons, Tables, Toasts)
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
    initNavigation();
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
