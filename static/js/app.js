/**
 * UH Billing System — Global Application Utilities & UI Interactivity
 */

// 1. Toast Notification System
function showToast(message, type = 'success', duration = 3500) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const icons = {
    success: '✅',
    error: '❌',
    info: 'ℹ️',
    warning: '⚠️',
  };

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `<span>${icons[type] || '✨'}</span><span>${message}</span>`;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(100%)';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

// 2. Currency Formatter
function formatRupee(val) {
  const num = parseFloat(val) || 0;
  return '₹' + num.toFixed(2);
}

// 3. Modal Manager
function openModal(modalId) {
  const m = document.getElementById(modalId);
  if (m) {
    m.classList.add('active');
  }
}

function closeModal(modalId) {
  const m = document.getElementById(modalId);
  if (m) {
    m.classList.remove('active');
  }
}

// 4. Live Clock
function initClock() {
  const el = document.getElementById('clock-display');
  if (!el) return;

  function update() {
    const d = new Date();
    el.textContent = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  }
  update();
  setInterval(update, 1000);
}

// 5. Active Link Highlight
function highlightActiveNav() {
  const path = window.location.pathname;
  const navMap = [
    { prefix: '/dashboard', id: 'nav-dashboard' },
    { prefix: '/orders/pos', id: null }, // Handled by POS button
    { prefix: '/orders', id: 'nav-orders' },
    { prefix: '/bills', id: 'nav-bills' },
    { prefix: '/payments', id: 'nav-payments' },
    { prefix: '/tables', id: 'nav-tables' },
    { prefix: '/menu', id: 'nav-menu' },
    { prefix: '/categories', id: 'nav-categories' },
    { prefix: '/customers', id: 'nav-customers' },
    { prefix: '/inventory', id: 'nav-inventory' },
    { prefix: '/reports', id: 'nav-reports' },
    { prefix: '/settings', id: 'nav-settings' },
  ];

  for (const item of navMap) {
    if (path.startsWith(item.prefix)) {
      if (item.id) {
        const link = document.getElementById(item.id);
        if (link) link.classList.add('active');
      }
      break;
    }
  }
}

// 6. Global Shortcuts & Modal backdrop dismissal
document.addEventListener('DOMContentLoaded', () => {
  initClock();
  highlightActiveNav();

  // Close modals on clicking backdrop
  document.querySelectorAll('.modal-overlay').forEach((overlay) => {
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) {
        overlay.classList.remove('active');
      }
    });
  });

  // Global keydown listeners
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      document.querySelectorAll('.modal-overlay.active').forEach((m) => m.classList.remove('active'));
    }
  });
});


/* ============================================================
   Mobile: inject hamburger + overlay, toggle sidebar
   ============================================================ */
(function () {
  function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

  function ensureHamburger() {
    if (document.getElementById('mobile-hamburger')) return;
    var btn = document.createElement('button');
    btn.id = 'mobile-hamburger';
    btn.type = 'button';
    btn.innerHTML = '&#9776;';  // ☰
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
    // close when a sidebar link is clicked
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

  function sync() {
    if (isMobile()) ensureHamburger();
    else removeHamburger();
  }

  document.addEventListener('DOMContentLoaded', sync);
  window.addEventListener('resize', sync);
})();
