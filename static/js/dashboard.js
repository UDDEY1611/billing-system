/**
 * UH Billing System — Dashboard controller
 * Loads: Revenue chart, Payment donut, Recent orders, Printer status.
 * Every loader is independent — one failure doesn't break the others.
 */
console.log('[dashboard.js] loaded');

function escHtml(v) {
  var d = document.createElement('div');
  d.textContent = v == null ? '' : String(v);
  return d.innerHTML;
}

function rupees(n) {
  var v = Number(n) || 0;
  return '\u20B9' + v.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/* 1. Revenue line chart */
async function loadRevenueChart(days) {
  var canvas = document.getElementById('revenueChart');
  if (!canvas) return;
  if (typeof Chart === 'undefined') { console.warn('[dashboard] Chart.js missing'); return; }
  try {
    var res = await fetch('/reports/api/daily-sales', { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    var data = await res.json();
    var rows = (data.rows || []).slice(-days);

    var labels = rows.length ? rows.map(function (r) {
      var d = new Date(r.date);
      return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short' });
    }) : ['No data'];
    var values = rows.length ? rows.map(function (r) { return r.total; }) : [0];

    if (window.__revenueChart) { try { window.__revenueChart.destroy(); } catch (e) {} }

    var ctx = canvas.getContext('2d');
    var grad = ctx.createLinearGradient(0, 0, 0, 260);
    grad.addColorStop(0, 'rgba(210,105,30,.35)');
    grad.addColorStop(1, 'rgba(210,105,30,.02)');

    window.__revenueChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels: labels,
        datasets: [{
          label: 'Revenue',
          data: values,
          borderColor: '#d2691e',
          backgroundColor: grad,
          borderWidth: 2.5,
          pointBackgroundColor: '#d2691e',
          pointRadius: 4,
          pointHoverRadius: 7,
          fill: true,
          tension: 0.4
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { color: 'rgba(148,163,184,.1)' }, ticks: { color: '#94a3b8', font: { size: 11 } } },
          y: { grid: { color: 'rgba(148,163,184,.1)' }, ticks: { color: '#94a3b8', font: { size: 11 } } }
        }
      }
    });
    console.log('[dashboard] revenue chart rendered');
  } catch (e) { console.warn('[dashboard] revenue chart:', e.message); }
}

/* 2. Payment methods donut */
async function loadPaymentChart() {
  var canvas = document.getElementById('paymentChart');
  if (!canvas) return;
  if (typeof Chart === 'undefined') return;
  try {
    var res = await fetch('/reports/api/payment-breakdown', { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    var data = await res.json();
    data = Array.isArray(data) ? data : [];

    var labels = data.length ? data.map(function (d) { return (d.method || 'other').toUpperCase(); }) : ['No data'];
    var values = data.length ? data.map(function (d) { return d.total || 0; }) : [1];
    var colors = ['#d2691e', '#06b6d4', '#8b5cf6', '#10b981', '#f59e0b'];
    var bg = data.length ? colors.slice(0, data.length) : ['#334155'];

    if (window.__paymentChart) { try { window.__paymentChart.destroy(); } catch (e) {} }

    window.__paymentChart = new Chart(canvas.getContext('2d'), {
      type: 'doughnut',
      data: { labels: labels, datasets: [{ data: values, backgroundColor: bg, borderColor: '#0b1220', borderWidth: 3 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: '62%', plugins: { legend: { display: false } } }
    });

    var legend = document.getElementById('donut-legend');
    if (legend) {
      if (!data.length) {
        legend.innerHTML = '<div style="color:#94a3b8;font-size:12px;padding:8px;">No payments yet</div>';
      } else {
        legend.innerHTML = labels.map(function (l, i) {
          return '<div style="display:flex;align-items:center;gap:8px;margin:6px 0;font-size:13px;">'
            + '<span style="width:10px;height:10px;border-radius:50%;background:' + bg[i] + ';"></span>'
            + '<span>' + escHtml(l) + '</span>'
            + '<span style="margin-left:auto;font-weight:700;color:#f3b06e;">' + rupees(values[i]) + '</span>'
            + '</div>';
        }).join('');
      }
    }
    console.log('[dashboard] payment chart rendered');
  } catch (e) { console.warn('[dashboard] payment chart:', e.message); }
}

/* 3. Recent orders */
async function loadRecentOrders() {
  var box = document.getElementById('recent-orders-list');
  if (!box) return;
  try {
    var res = await fetch('/orders/api/recent', { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    var orders = await res.json();
    orders = Array.isArray(orders) ? orders : [];

    if (!orders.length) {
      box.innerHTML = '<div style="text-align:center;padding:24px;color:#94a3b8;">'
        + '<div style="font-size:28px;margin-bottom:8px;">&#128203;</div>'
        + '<div style="font-size:13px;margin-bottom:10px;">No orders yet</div>'
        + '<a href="/orders/pos" style="display:inline-block;padding:8px 16px;background:#d2691e;color:#fff;border-radius:8px;text-decoration:none;font-size:13px;font-weight:700;">Create First Order</a>'
        + '</div>';
      return;
    }

    var sc = function (s) {
      if (s === 'completed') return { bg: 'rgba(16,185,129,.15)', fg: '#34d399' };
      if (s === 'pending')   return { bg: 'rgba(245,158,11,.15)', fg: '#fbbf24' };
      if (s === 'cancelled') return { bg: 'rgba(239,68,68,.15)',  fg: '#fca5a5' };
      return { bg: 'rgba(148,163,184,.15)', fg: '#cbd5e1' };
    };

    box.innerHTML = orders.map(function (o) {
      var c = sc(o.status);
      return '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid rgba(148,163,184,.12);">'
        + '<div style="min-width:0;flex:1;">'
          + '<div style="font-weight:800;font-size:13.5px;color:#e6ecf4;">#' + parseInt(o.id, 10) + ' &middot; ' + escHtml(o.customer_name || 'Walk-in') + '</div>'
          + '<div style="font-size:11px;color:#94a3b8;margin-top:2px;">' + escHtml(o.created_at || '') + '</div>'
        + '</div>'
        + '<div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;">'
          + '<span style="background:' + c.bg + ';color:' + c.fg + ';font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:100px;text-transform:uppercase;">' + escHtml(o.status || '') + '</span>'
          + '<span style="font-weight:800;font-size:13.5px;color:#f3b06e;">' + rupees(o.total_amount) + '</span>'
        + '</div>'
      + '</div>';
    }).join('');
    console.log('[dashboard] recent orders rendered (' + orders.length + ')');
  } catch (e) {
    box.innerHTML = '<div style="color:#fca5a5;padding:16px;font-size:12.5px;">Could not load: ' + escHtml(e.message) + '</div>';
  }
}

/* 4. Printer status */
async function loadPrinterStatus() {
  var banner = document.getElementById('printer-status-banner');
  var grid   = document.getElementById('printer-grid');
  if (!banner) return;
  try {
    var res = await fetch('/printers/status', { cache: 'no-store' });
    var data = await res.json();
    if (!data.online) {
      banner.style.background = 'rgba(148,163,184,.15)';
      banner.style.color = 'var(--text-dim, #94a3b8)';
      banner.textContent = 'Print server offline — normal unless you run python print_server.py';
      if (grid) grid.innerHTML = '';
      return;
    }
    banner.style.background = 'rgba(16,185,129,.15)';
    banner.style.color = '#86efac';
    banner.textContent = 'Print server online · ' + (data.printers || []).length + ' printer(s) configured';
    if (grid && data.printers) {
      grid.innerHTML = data.printers.map(function (name) {
        var safe = escHtml(name);
        return '<div style="padding:12px;border:1px solid rgba(148,163,184,.25);border-radius:10px;background:rgba(255,255,255,.03);">'
          + '<div style="font-weight:700;font-size:13.5px;margin-bottom:8px;">' + safe + '</div>'
          + '<button type="button" data-test="' + safe + '" style="padding:6px 12px;background:#d2691e;color:#fff;border:none;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;font-family:inherit;">Test print</button>'
        + '</div>';
      }).join('');
      grid.querySelectorAll('[data-test]').forEach(function (b) {
        b.addEventListener('click', async function () {
          b.textContent = 'Testing...';
          try {
            var r = await fetch('/printers/test/' + b.dataset.test, { method: 'POST' });
            var d = await r.json();
            b.textContent = d.success ? 'Sent' : 'Failed';
          } catch (e) { b.textContent = 'Error'; }
          setTimeout(function () { b.textContent = 'Test print'; }, 2500);
        });
      });
    }
  } catch (e) {
    banner.style.background = 'rgba(148,163,184,.15)';
    banner.style.color = 'var(--text-dim, #94a3b8)';
    banner.textContent = 'Print server: unreachable';
    if (grid) grid.innerHTML = '';
  }
}

/* 5. Boot */
document.addEventListener('DOMContentLoaded', function () {
  console.log('[dashboard] booting widgets');
  loadRevenueChart(7);
  loadPaymentChart();
  loadRecentOrders();
  loadPrinterStatus();

  document.querySelectorAll('.chart-tab').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelectorAll('.chart-tab').forEach(function (x) { x.classList.remove('active'); });
      b.classList.add('active');
      loadRevenueChart(parseInt(b.dataset.period, 10) || 7);
    });
  });

  setInterval(loadPrinterStatus, 15000);
});

window.loadRevenueChart  = loadRevenueChart;
window.loadPaymentChart  = loadPaymentChart;
window.loadRecentOrders  = loadRecentOrders;
window.loadPrinterStatus = loadPrinterStatus;
