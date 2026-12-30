(function () {
  'use strict';

  var list = document.getElementById('kitchen-orders');
  var message = document.getElementById('kitchen-status');
  var refresh = document.getElementById('kitchen-refresh');
  if (!list || !message || !refresh) return;

  var loading = false;
  var updatingItem = false;

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  async function readResponse(response) {
    var text = await response.text();
    var data;
    try { data = text ? JSON.parse(text) : {}; }
    catch (_) { data = null; }
    if (!response.ok) {
      var detail = data && (data.detail || data.message);
      throw new Error(detail || 'Kitchen request failed (' + response.status + ').');
    }
    if (data === null) throw new Error('The server returned an unreadable response. Please refresh.');
    return data;
  }

  function render(orders) {
    if (!Array.isArray(orders)) throw new Error('The kitchen order list could not be read. Please refresh.');
    if (!orders.length) {
      list.innerHTML = '';
      message.textContent = 'No active kitchen orders.';
      message.className = '';
      return;
    }

    list.innerHTML = orders.map(function (order) {
      var items = (Array.isArray(order.items) ? order.items : []).map(function (item) {
        var next = { pending: 'preparing', preparing: 'ready' }[String(item.status || '').toLowerCase()];
        var status = String(item.status || 'pending').toLowerCase();
        var action = next
          ? '<button class="btn btn-primary" type="button" data-item="' + esc(item.id) + '" data-status="' + next + '">' +
              (next === 'ready' ? 'Mark ready' : 'Start preparing') + '</button>'
          : '';
        return '<li class="kitchen-item kitchen-item--' + esc(status) + '">' +
          '<div class="kitchen-item-copy"><strong>' + esc(item.quantity) + ' × ' + esc(item.name) + '</strong>' +
          '<span class="badge badge-info">' + esc(status) + '</span>' +
          (item.notes ? '<div class="kitchen-item-note">' + esc(item.notes) + '</div>' : '') + '</div>' + action + '</li>';
      }).join('');

      return '<article class="kitchen-card"><h3>' + esc(order.kot_number || order.order_number || ('Order #' + order.id)) + '</h3>' +
        '<div class="kitchen-meta">' + esc(order.order_type || 'Order') +
        (order.table_number ? ' · Table ' + esc(order.table_number) : '') +
        (order.created_at ? ' · ' + esc(order.created_at) : '') + '</div>' +
        '<ul class="kitchen-items">' + items + '</ul>' +
        (order.notes ? '<p class="kitchen-order-note"><strong>Order notes:</strong> ' + esc(order.notes) + '</p>' : '') +
        '<div class="kitchen-actions"><a class="btn btn-secondary" target="_blank" rel="noopener" href="/orders/kot-html/' +
          encodeURIComponent(order.id) + '?width=80">Print KOT</a></div></article>';
    }).join('');

    message.textContent = orders.length + ' active order' + (orders.length === 1 ? '' : 's') + ' · refreshes every 5 seconds';
    message.className = '';
  }

  async function load(manual) {
    if (loading || updatingItem) return;
    loading = true;
    if (manual) {
      refresh.disabled = true;
      refresh.setAttribute('aria-busy', 'true');
      if (!list.children.length) message.textContent = 'Loading kitchen orders…';
    }
    try {
      var response = await fetch('/orders/api/kitchen', {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
        cache: 'no-store'
      });
      var orders = await readResponse(response);
      render(orders);
    } catch (error) {
      message.textContent = error.message || 'Kitchen orders could not be loaded. Please refresh.';
      message.className = 'kitchen-error';
    } finally {
      loading = false;
      refresh.disabled = false;
      refresh.removeAttribute('aria-busy');
    }
  }

  list.addEventListener('click', async function (event) {
    var button = event.target.closest('[data-item][data-status]');
    if (!button || updatingItem) return;
    updatingItem = true;
    button.disabled = true;
    var updateError = '';
    message.className = '';
    try {
      var response = await fetch('/orders/api/items/' + encodeURIComponent(button.dataset.item) + '/status', {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ status: button.dataset.status })
      });
      await readResponse(response);
      message.textContent = 'Order item updated.';
    } catch (error) {
      updateError = error.message || 'The order item could not be updated. Please try again.';
    } finally {
      updatingItem = false;
      await load(false);
      if (updateError) {
        message.textContent = updateError;
        message.className = 'kitchen-error';
      }
    }
  });

  refresh.addEventListener('click', function () { load(true); });
  load(true);
  window.setInterval(function () {
    if (!document.hidden) load(false);
  }, 5000);
}());
