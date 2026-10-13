/**
 * UH Billing System — Customers Controller (v3)
 */
console.log('[customers.js v3] loaded');

function openModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
}
function closeModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
}

function openAddCustomerModal() {
  var idEl = document.getElementById('customer-id');
  var form = document.getElementById('customer-form');
  if (idEl) idEl.value = '';
  if (form) form.reset();
  var title = document.getElementById('customer-modal-title');
  if (title) title.textContent = 'Add Customer';
  openModal('customer-modal');
}

function editCustomer(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-customer-id="' + id + '"]');
  if (!row) { console.warn('[customers] row not found for', id); return; }

  function txt(sel) {
    var el = row.querySelector(sel);
    var v = el ? el.textContent.trim() : '';
    return (v === '—') ? '' : v;
  }

  document.getElementById('customer-id').value = id;
  document.getElementById('customer-name').value = txt('.cust-name');
  document.getElementById('customer-phone').value = txt('.cust-phone');
  document.getElementById('customer-email').value = txt('.cust-email');
  document.getElementById('customer-address').value = '';
  document.getElementById('customer-modal-title').textContent = 'Edit Customer: ' + txt('.cust-name');
  openModal('customer-modal');
}

async function saveCustomer(e) {
  e.preventDefault();
  var id      = (document.getElementById('customer-id').value || '').trim();
  var name    = (document.getElementById('customer-name').value || '').trim();
  var phone   = (document.getElementById('customer-phone').value || '').trim();
  var email   = (document.getElementById('customer-email').value || '').trim();
  var address = (document.getElementById('customer-address').value || '').trim();

  if (!name) { alert('Customer name is required'); return; }

  var payload = {
    name: name,
    phone: phone || null,
    email: email || null,
    address: address || null,
  };

  var url    = id ? ('/customers/api/' + id) : '/customers/api';
  var method = id ? 'PUT' : 'POST';

  try {
    var res  = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error((data && (data.detail || data.message)) || ('Save failed: ' + res.status));
    }
    if (typeof showToast === 'function') showToast('Customer "' + name + '" saved', 'success');
    closeModal('customer-modal');
    setTimeout(function () { window.location.reload(); }, 500);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

async function deleteCustomer(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-customer-id="' + id + '"]');
  var name = '';
  if (row) {
    var nameEl = row.querySelector('.cust-name');
    if (nameEl) name = nameEl.textContent.trim();
  }
  if (!name) name = 'customer #' + id;

  if (!confirm('Delete "' + name + '"? This cannot be undone.')) return;

  try {
    var res = await fetch('/customers/api/' + id, { method: 'DELETE' });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error((data && (data.detail || data.message)) || ('Delete failed: ' + res.status));
    }
    if (typeof showToast === 'function') showToast('Deleted "' + name + '"', 'success');
    if (row) row.remove();
    setTimeout(function () { window.location.reload(); }, 400);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

function searchCustomers() {
  var q = (document.getElementById('customer-search-input') || {}).value || '';
  q = q.toLowerCase().trim();
  document.querySelectorAll('#customers-table-body tr').forEach(function (row) {
    if (!q) { row.style.display = ''; return; }
    row.style.display = row.textContent.toLowerCase().indexOf(q) !== -1 ? '' : 'none';
  });
}

window.openAddCustomerModal = openAddCustomerModal;
window.editCustomer         = editCustomer;
window.saveCustomer         = saveCustomer;
window.deleteCustomer       = deleteCustomer;
window.searchCustomers      = searchCustomers;
window.openModal            = openModal;
window.closeModal           = closeModal;

/* fallback delegation in case any inline onclick is broken by quotes */
document.addEventListener('DOMContentLoaded', function () {
  document.body.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('button[onclick]');
    if (!btn) return;
    var oc = btn.getAttribute('onclick') || '';
    var m;
    if ((m = oc.match(/deleteCustomer\((\d+)\)/)))      { window.deleteCustomer(m[1]); }
    else if ((m = oc.match(/editCustomer\((\d+)\)/)))   { window.editCustomer(m[1]); }
    else if (oc.indexOf('openAddCustomerModal') !== -1) { window.openAddCustomerModal(); }
  });
});
