(function () {
  'use strict';
  var list = document.getElementById('kitchen-orders');
  var message = document.getElementById('kitchen-status');
  var transitions = {
    pending: { next: 'preparing', label: 'Start preparing' },
    preparing: { next: 'ready', label: 'Mark ready' },
    ready: { next: 'completed', label: 'Complete order' }
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }

  function actionButton(order, status, label, style) {
    return '<button class="btn ' + style + '" type="button" data-order="' + order.id +
      '" data-status="' + status + '">' + label + '</button>';
  }

  function render(orders) {
    if (!orders.length) {
      list.innerHTML = '';
      message.textContent = 'No active kitchen orders.';
      return;
    }
    message.textContent = orders.length + ' active order' + (orders.length === 1 ? '' : 's') + ' · refreshes every 5 seconds';
    list.innerHTML = orders.map(function (order) {
      var transition = transitions[order.status];
      var actions = transition ? actionButton(order, transition.next, transition.label, 'btn-primary') : '';
      if (!order.bill_id) {
        actions += actionButton(order, 'cancelled', 'Cancel', 'btn-danger');
      }
      var items = (order.items || []).map(function (item) {
        return '<li><strong>' + escapeHtml(item.quantity) + ' ×</strong> ' + escapeHtml(item.name) + '</li>';
      }).join('');
      return '<article class="kitchen-card">' +
        '<h3>' + escapeHtml(order.kot_number || order.order_number) + '</h3>' +
        '<div class="kitchen-meta">' + escapeHtml(order.order_type) +
        (order.table_number ? ' · Table ' + escapeHtml(order.table_number) : '') +
        ' · ' + escapeHtml(order.created_at) + ' · ' + escapeHtml(order.status) + '</div>' +
        '<ul class="kitchen-items">' + items + '</ul>' +
        (order.notes ? '<p><strong>Notes:</strong> ' + escapeHtml(order.notes) + '</p>' : '') +
        '<div class="kitchen-actions">' + actions +
        '<a class="btn btn-secondary" target="_blank" rel="noopener" href="/orders/kot-html/' +
        encodeURIComponent(order.id) + '?width=80">Print KOT</a></div></article>';
    }).join('');
  }

  async function load() {
    try {
      var response = await fetch('/orders/api/kitchen', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error('Kitchen orders could not be loaded (' + response.status + ').');
      render(await response.json());
    } catch (error) {
      message.textContent = error.message;
      message.className = 'kitchen-error';
    }
  }

  list.addEventListener('click', async function (event) {
    var button = event.target.closest('button[data-order]');
    if (!button) return;
    button.disabled = true;
    try {
      var response = await fetch('/orders/api/' + encodeURIComponent(button.dataset.order) + '/status', {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ status: button.dataset.status })
      });
      var result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Order status could not be updated.');
      await load();
    } catch (error) {
      message.textContent = error.message;
      message.className = 'kitchen-error';
      button.disabled = false;
    }
  });

  document.getElementById('kitchen-refresh').addEventListener('click', load);
  load();
  window.setInterval(function () {
    if (!document.hidden) load();
  }, 5000);
}());
