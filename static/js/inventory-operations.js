(function () {
  'use strict';
  var supplierRows = document.getElementById('supplier-rows');
  var purchaseRows = document.getElementById('purchase-rows');
  var suppliers = [];
  var items = [];
  var idempotencyKey = newKey();

  function newKey() {
    return window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID() :
      'purchase-' + Date.now() + '-' + Math.random().toString(16).slice(2);
  }
  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }
  function say(id, text, failed) {
    var node = document.getElementById(id);
    node.textContent = text;
    node.className = failed ? 'kitchen-error' : '';
  }
  async function request(url, options) {
    var response = await fetch(url, Object.assign({ credentials: 'same-origin', headers: { Accept: 'application/json' } }, options || {}));
    var data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Request failed (' + response.status + ')');
    return data;
  }
  async function loadSuppliers() {
    suppliers = await request('/inventory/api/suppliers');
    supplierRows.innerHTML = suppliers.map(function (supplier) {
      return '<tr><td>' + escapeHtml(supplier.name) + '</td><td>' + escapeHtml(supplier.phone) +
        '</td><td>' + escapeHtml(supplier.email) + '</td><td>' + (supplier.is_active ? 'Active' : 'Inactive') +
        '</td><td>' + (supplier.is_active ? '<button class="btn btn-secondary btn-sm" data-deactivate="' +
        supplier.id + '">Deactivate</button>' : '') + '</td></tr>';
    }).join('') || '<tr><td colspan="5">No suppliers recorded.</td></tr>';
    var select = document.getElementById('purchase-supplier');
    select.innerHTML = '<option value="">Not specified</option>' + suppliers.filter(function (s) { return s.is_active; }).map(function (supplier) {
      return '<option value="' + supplier.id + '">' + escapeHtml(supplier.name) + '</option>';
    }).join('');
  }
  async function loadPurchases() {
    var data = await request('/inventory/api/purchases?limit=100');
    var itemNames = {};
    var supplierNames = {};
    items.forEach(function (item) { itemNames[item.id] = item.name; });
    suppliers.forEach(function (supplier) { supplierNames[supplier.id] = supplier.name; });
    purchaseRows.innerHTML = data.map(function (purchase) {
      return '<tr><td>' + escapeHtml(purchase.purchase_date) + '</td><td>' +
        escapeHtml(itemNames[purchase.inventory_item_id] || ('#' + purchase.inventory_item_id)) + '</td><td>' +
        escapeHtml(supplierNames[purchase.supplier_id] || '—') + '</td><td>' +
        escapeHtml(purchase.quantity) + '</td><td>₹' + escapeHtml(purchase.total_cost) +
        '</td><td>₹' + escapeHtml(purchase.amount_paid) + '</td><td>' +
        escapeHtml(purchase.payment_status) + '</td><td>' + escapeHtml(purchase.reference || '—') + '</td></tr>';
    }).join('') || '<tr><td colspan="8">No purchases recorded.</td></tr>';
  }
  async function load() {
    try {
      var results = await Promise.all([
        request('/inventory/api/items'),
        loadSuppliers()
      ]);
      items = results[0];
      var itemSelect = document.getElementById('purchase-item');
      itemSelect.innerHTML = items.map(function (item) {
        return '<option value="' + item.id + '">' + escapeHtml(item.name) + ' (' + escapeHtml(item.unit) + ')</option>';
      }).join('');
      await loadPurchases();
    } catch (error) {
      say('purchase-message', error.message, true);
    }
  }

  document.getElementById('supplier-form').addEventListener('submit', async function (event) {
    event.preventDefault();
    try {
      await request('/inventory/api/suppliers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          name: document.getElementById('supplier-name').value,
          phone: document.getElementById('supplier-phone').value || null,
          email: document.getElementById('supplier-email').value || null,
          address: document.getElementById('supplier-address').value || null
        })
      });
      this.reset();
      say('supplier-message', 'Supplier saved.');
      await loadSuppliers();
    } catch (error) {
      say('supplier-message', error.message, true);
    }
  });
  supplierRows.addEventListener('click', async function (event) {
    var button = event.target.closest('[data-deactivate]');
    if (!button) return;
    try {
      await request('/inventory/api/suppliers/' + encodeURIComponent(button.dataset.deactivate), { method: 'DELETE' });
      await loadSuppliers();
    } catch (error) {
      say('supplier-message', error.message, true);
    }
  });
  document.getElementById('purchase-form').addEventListener('submit', async function (event) {
    event.preventDefault();
    var submit = this.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      await request('/inventory/api/purchases', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
          'X-Idempotency-Key': idempotencyKey
        },
        body: JSON.stringify({
          inventory_item_id: Number(document.getElementById('purchase-item').value),
          supplier_id: document.getElementById('purchase-supplier').value || null,
          quantity: document.getElementById('purchase-quantity').value,
          unit_cost: document.getElementById('purchase-unit-cost').value,
          amount_paid: document.getElementById('purchase-paid').value || '0',
          payment_method: document.getElementById('purchase-method').value || null,
          reference: document.getElementById('purchase-reference').value || null
        })
      });
      this.reset();
      idempotencyKey = newKey();
      say('purchase-message', 'Purchase saved and stock updated.');
      await loadPurchases();
    } catch (error) {
      say('purchase-message', error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
  load();
}());
