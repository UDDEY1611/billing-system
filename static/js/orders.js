/**
 * UH Billing System — Orders Controller (clean v3)
 */
console.log('[orders.js v3] loaded');

var orderToDelete = null;
var activeStatusFilter = 'all';

async function viewOrderDetails(orderId) {
  try {
    var res = await fetch('/orders/api/' + orderId);
    if (!res.ok) throw new Error('Order not found');
    var order = await res.json();
    function setText(id, value) { var el = document.getElementById(id); if (el) el.textContent = value; }
    var num = order.order_number || ('#' + order.id);
    setText('order-details-title', 'Order details: ' + num);
    setText('modal-order-customer', order.customer_name || 'Walk-in');
    var ot = (order.order_type || 'dine-in').toString().toUpperCase();
    setText('modal-order-type', order.table_number ? (ot + ' (' + order.table_number + ')') : ot);
    setText('modal-order-status', order.status || '—');
    setText('modal-order-date', order.created_at || '—');
    setText('modal-order-total', '\u20b9' + Number(order.total_amount || 0).toFixed(2));
    var notes = document.getElementById('modal-order-notes');
    if (notes) { notes.textContent = order.notes ? ('Notes: ' + order.notes) : ''; notes.hidden = !order.notes; }
    var tbody = document.getElementById('modal-order-items-body');
    if (tbody) {
      tbody.innerHTML = '';
      var items = order.items || [];
      if (!items.length) tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-dim);padding:16px;">No items</td></tr>';
      else items.forEach(function (it) {
        var tr = document.createElement('tr');
        [it.item_name || 'Item', String(it.quantity || 0), '\u20b9' + Number(it.unit_price || 0).toFixed(2), '\u20b9' + Number(it.subtotal || 0).toFixed(2)].forEach(function (v, i) {
          var td = document.createElement('td'); td.textContent = v;
          if (i === 1) td.style.textAlign = 'center';
          if (i > 1) td.style.textAlign = 'right';
          if (i === 3) td.style.fontWeight = 'bold';
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }
    var kotBtn = document.getElementById('modal-order-kot-btn');
    if (kotBtn) kotBtn.onclick = function () { window.open('/orders/kot-html/' + order.id, '_blank', 'width=380,height=500'); };
    var modal = document.getElementById('order-details-modal');
    if (modal) { modal.classList.add('active'); modal.style.display = 'flex'; }
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error'); else alert(err.message);
  }
}

function promptDeleteOrder(orderId) {
  orderToDelete = orderId;
  var modal = document.getElementById('delete-order-modal');
  if (modal) { modal.style.display = 'flex'; modal.classList.add('active'); }
}

function closeDeleteModal(modalId) {
  orderToDelete = null;
  var modal = document.getElementById(modalId);
  if (modal) { modal.style.display = 'none'; modal.classList.remove('active'); }
}

function closeModal(id) {
  var el = document.getElementById(id);
  if (el) {
    el.style.display = 'none';
    el.classList.remove('active');
  }
}

async function confirmDeleteOrder() {
  if (!orderToDelete) return;
  try {
    var res = await fetch('/orders/api/' + orderToDelete, { method: 'DELETE' });
    var data = await res.json().catch(function () { return {}; });
    if (res.ok && (data.status === 'success' || data.success || data.ok || data.deleted)) {
      if (typeof showToast === 'function') showToast('Order deleted', 'success');
      setTimeout(function () { window.location.reload(); }, 500);
    } else {
      if (typeof showToast === 'function') showToast(data.detail || data.message || 'Delete failed', 'error');
    }
  } catch (e) {
    if (typeof showToast === 'function') showToast(e.message, 'error'); else alert(e.message);
  } finally {
    closeDeleteModal('delete-order-modal');
  }
}

function promptClearAll() {
  var modal = document.getElementById('clear-all-modal');
  if (modal) { modal.style.display = 'flex'; modal.classList.add('active'); }
}

async function confirmClearAll() {
  try {
    var res = await fetch('/orders/api/clear-all', { method: 'DELETE' });
    var data = await res.json().catch(function () { return {}; });
    if (res.ok && (data.status === 'success' || data.success || data.ok)) {
      if (typeof showToast === 'function') showToast('All orders cleared', 'success');
      setTimeout(function () { window.location.reload(); }, 500);
    } else {
      if (typeof showToast === 'function') showToast(data.detail || data.message || 'Clear failed', 'error');
    }
  } catch (e) {
    if (typeof showToast === 'function') showToast(e.message, 'error'); else alert(e.message);
  } finally {
    closeDeleteModal('clear-all-modal');
  }
}

function filterByStatus(status, btn) {
  activeStatusFilter = status;
  document.querySelectorAll('.status-filter-pills .cat-pill').forEach(function (b) { b.classList.remove('active'); });
  if (btn) btn.classList.add('active');
  document.querySelectorAll('#orders-table-body tr').forEach(function (row) {
    var s = row.getAttribute('data-status');
    row.style.display = (activeStatusFilter === 'all' || s === activeStatusFilter) ? '' : 'none';
  });
}

function searchOrders() {
  var el = document.getElementById('order-search-input');
  var q = (el ? el.value : '').toLowerCase().trim();
  document.querySelectorAll('#orders-table-body tr').forEach(function (row) {
    var text = row.textContent.toLowerCase();
    var s = row.getAttribute('data-status');
    var ok = (!q || text.indexOf(q) !== -1) && (activeStatusFilter === 'all' || s === activeStatusFilter);
    row.style.display = ok ? '' : 'none';
  });
}

window.viewOrderDetails   = viewOrderDetails;
window.promptDeleteOrder  = promptDeleteOrder;
window.closeDeleteModal   = closeDeleteModal;
window.confirmDeleteOrder = confirmDeleteOrder;
window.promptClearAll     = promptClearAll;
window.confirmClearAll    = confirmClearAll;
window.filterByStatus     = filterByStatus;
window.searchOrders       = searchOrders;
window.closeModal          = closeModal;
