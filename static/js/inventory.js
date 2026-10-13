/**
 * UH Billing System — Inventory Controller (v3)
 */
console.log('[inventory.js v3] loaded');

function openModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
}
function closeModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
}

/* ============ ADD ITEM ============ */
function openAddItemModal() {
  var idEl = document.getElementById('item-id');
  var form = document.getElementById('item-form');
  if (idEl) idEl.value = '';
  if (form) form.reset();
  document.getElementById('item-unit').value = 'pcs';
  document.getElementById('item-qty').value = '0';
  document.getElementById('item-reorder').value = '0';
  document.getElementById('item-cost').value = '0';
  document.getElementById('item-modal-title').textContent = 'Add Inventory Item';
  openModal('item-modal');
}

/* ============ EDIT ITEM (id only — read the rest from the DOM) ============ */
function editItem(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-item-id="' + id + '"]');
  if (!row) { console.warn('[inventory] row not found for', id); return; }

  function txt(sel) {
    var el = row.querySelector(sel);
    var v = el ? el.textContent.trim() : '';
    return (v === '—') ? '' : v;
  }

  document.getElementById('item-id').value = id;
  document.getElementById('item-name').value = txt('.inv-name');
  document.getElementById('item-unit').value = txt('.inv-unit') || 'pcs';
  document.getElementById('item-qty').value = parseFloat(txt('.inv-qty')) || 0;
  document.getElementById('item-reorder').value = parseFloat(txt('.inv-reorder')) || 0;
  document.getElementById('item-cost').value = parseFloat(txt('.inv-cost')) || 0;
  document.getElementById('item-supplier').value = txt('.inv-supplier');
  document.getElementById('item-modal-title').textContent = 'Edit Item: ' + txt('.inv-name');
  openModal('item-modal');
}

/* ============ SAVE ITEM ============ */
async function saveItem(e) {
  e.preventDefault();
  var id = (document.getElementById('item-id').value || '').trim();
  var payload = {
    name: (document.getElementById('item-name').value || '').trim(),
    unit: document.getElementById('item-unit').value,
    quantity: parseFloat(document.getElementById('item-qty').value) || 0,
    reorder_level: parseFloat(document.getElementById('item-reorder').value) || 0,
    cost_per_unit: parseFloat(document.getElementById('item-cost').value) || 0,
    supplier: (document.getElementById('item-supplier').value || '').trim() || null,
  };
  if (!payload.name) { alert('Item name is required'); return; }

  var url    = id ? ('/inventory/api/items/' + id) : '/inventory/api/items';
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
    if (typeof showToast === 'function') showToast('Item "' + payload.name + '" saved', 'success');
    closeModal('item-modal');
    setTimeout(function () { window.location.reload(); }, 500);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ============ DELETE ITEM ============ */
async function deleteItem(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-item-id="' + id + '"]');
  var name = '';
  if (row) {
    var el = row.querySelector('.inv-name');
    if (el) name = el.textContent.trim();
  }
  if (!name) name = 'item #' + id;
  if (!confirm('Delete "' + name + '"? This cannot be undone.')) return;

  try {
    var res = await fetch('/inventory/api/items/' + id, { method: 'DELETE' });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error((data && (data.detail || data.message)) || ('Delete failed: ' + res.status));
    if (typeof showToast === 'function') showToast('Deleted "' + name + '"', 'success');
    if (row) row.remove();
    setTimeout(function () { window.location.reload(); }, 400);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ============ STOCK MOVEMENT ============ */
function openMovementModal() {
  var form = document.getElementById('movement-form');
  if (form) form.reset();
  openModal('movement-modal');
}

async function saveMovement(e) {
  e.preventDefault();
  var itemId = document.getElementById('mov-item').value;
  var type   = document.getElementById('mov-type').value;
  var qty    = parseFloat(document.getElementById('mov-qty').value) || 0;
  var reason = (document.getElementById('mov-reason').value || '').trim() || null;
  var ref    = (document.getElementById('mov-ref').value || '').trim() || null;

  if (!itemId) { alert('Please choose an item'); return; }
  if (qty <= 0) { alert('Quantity must be greater than zero'); return; }

  var payload = {
    inventory_item_id: parseInt(itemId, 10),
    movement_type: type,
    quantity: qty,
    reason: reason,
    reference: ref,
  };

  try {
    var res  = await fetch('/inventory/api/movements', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error((data && (data.detail || data.message)) || ('Movement failed: ' + res.status));
    }
    if (typeof showToast === 'function') showToast('Stock movement recorded', 'success');
    closeModal('movement-modal');
    setTimeout(function () { window.location.reload(); }, 500);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ============ expose to window ============ */
window.openAddItemModal = openAddItemModal;
window.editItem         = editItem;
window.saveItem         = saveItem;
window.deleteItem       = deleteItem;
window.openMovementModal = openMovementModal;
window.saveMovement     = saveMovement;
window.openModal        = openModal;
window.closeModal       = closeModal;

/* ============ fallback delegation ============ */
document.addEventListener('DOMContentLoaded', function () {
  document.body.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('button[onclick]');
    if (!btn) return;
    var oc = btn.getAttribute('onclick') || '';
    var m;
    if ((m = oc.match(/deleteItem\((\d+)\)/)))      { window.deleteItem(m[1]); }
    else if ((m = oc.match(/editItem\((\d+)\)/)))   { window.editItem(m[1]); }
    else if (oc.indexOf('openAddItemModal') !== -1) { window.openAddItemModal(); }
    else if (oc.indexOf('openMovementModal') !== -1){ window.openMovementModal(); }
  });
});
