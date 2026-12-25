(function () {
  'use strict';
  var list = document.getElementById('running-orders-list');
  var message = document.getElementById('running-orders-message');
  var staffView = document.body.dataset.staffView === 'true';
  var canBill = document.body.dataset.canBill === 'true';
  var previousStatuses = new Map();
  var firstLoad = true;

  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }

  function statusLabel(status) {
    return {
      pending: 'Sent to kitchen',
      preparing: 'Kitchen is preparing',
      ready: 'Ready to serve',
      completed: 'Kitchen complete'
    }[status] || status;
  }

  function render(orders) {
    var newlyReady = [];
    orders.forEach(function (order) {
      if (!firstLoad && order.status === 'ready' && previousStatuses.get(order.id) !== 'ready') {
        newlyReady.push(order.table_number || order.order_number || ('#' + order.id));
      }
      previousStatuses.set(order.id, order.status);
    });
    firstLoad = false;

    if (newlyReady.length) {
      message.textContent = 'Kitchen marked ready: ' + newlyReady.join(', ');
      message.style.color = '#34d399';
    } else {
      message.textContent = orders.length
        ? orders.length + (staffView ? ' of your table orders are still open.' : ' open dine-in orders · updates automatically.')
        : (staffView ? 'You have no open dine-in orders.' : 'No open dine-in orders to bill.');
      message.style.color = '';
    }

    list.innerHTML = orders.map(function (order) {
      var items = (order.items || []).map(function (item) {
        return '<li><strong>' + escapeHtml(item.quantity) + ' ×</strong> ' + escapeHtml(item.name) + '</li>';
      }).join('');
      var billLink = canBill
        ? '<a class="btn btn-primary" href="/orders/pos?existing_order_id=' + encodeURIComponent(order.id) + '">Bill this table</a>'
        : '';
      var isReady = order.status === 'ready';
      return '<article class="running-order-card' + (isReady ? ' is-ready' : '') + '">' +
        '<div class="running-order-heading"><div><h2>Table ' + escapeHtml(order.table_number || 'Not assigned') + '</h2>' +
        '<div class="running-order-meta">' + escapeHtml(order.kot_number || order.order_number || ('Order #' + order.id)) +
        (order.customer_name ? ' · ' + escapeHtml(order.customer_name) : '') + '<br>' + escapeHtml(order.created_at) + '</div></div>' +
        '<span class="badge ' + (isReady ? 'badge-success' : 'badge-info') + '">' + escapeHtml(statusLabel(order.status)) + '</span></div>' +
        (isReady ? '<p class="running-order-update">Kitchen marked this order ready.</p>' : '<p class="running-order-update"></p>') +
        '<ul class="running-order-items">' + items + '</ul>' +
        '<div class="running-order-actions">' + billLink + '</div></article>';
    }).join('');
  }

  async function load() {
    try {
      var response = await fetch('/orders/api/running', { cache: 'no-store', credentials: 'same-origin', headers: { Accept: 'application/json' } });
      var data = await response.json().catch(function () { return []; });
      if (!response.ok) throw new Error(data.detail || 'Open table orders could not be loaded.');
      render(data);
    } catch (error) {
      message.textContent = error.message;
      message.style.color = '#ef4444';
    }
  }

  load();
  window.setInterval(function () { if (!document.hidden) load(); }, 5000);
}());
