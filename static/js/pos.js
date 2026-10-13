/**
 * UH Billing System — POS Terminal Controller (clean v2)
 */
console.log('[pos.js v2] loaded');

/* ==================== state ==================== */
var cart = [];
var currentCategory = 'all';
var vegOnlyFilter = false;
var selectedPaymentMethod = 'cash';

/* ==================== helpers ==================== */
function getTaxPercent() {
  var v = Number(document.body.dataset.taxPercent);
  return (isFinite(v) && v >= 0) ? v : 5;
}
function getParcelCharge() {
  var el = document.getElementById('parcel-charge-select');
  return el ? (parseFloat(el.value) || 0) : 0;
}
function calculateCartTax(subtotal) {
  return Math.round((subtotal * getTaxPercent() / 100 + Number.EPSILON) * 100) / 100;
}
function rupee(n) {
  return '\u20b9' + (Number(n) || 0).toFixed(2);
}
function setText(id, v) {
  var el = document.getElementById(id);
  if (el) el.textContent = v;
}
function setVal(id, v) {
  var el = document.getElementById(id);
  if (el) el.value = v;
}
function getText(id) {
  var el = document.getElementById(id);
  return el ? el.value : '';
}
function safeToast(msg, type) {
  if (typeof showToast === 'function') showToast(msg, type || 'info');
  else console.log('[' + (type||'info') + ']', msg);
}
function safeOpenModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
}
function safeCloseModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
}

/* ==================== cart ==================== */
function addToCart(id, name, price, isVeg) {
  var existing = cart.find(function (i) { return i.id === id; });
  if (existing) existing.qty += 1;
  else cart.push({ id: id, name: name, price: parseFloat(price) || 0, qty: 1, isVeg: !!isVeg });
  renderCart();
  safeToast('Added ' + name, 'info');
}

function updateQty(id, delta) {
  var item = cart.find(function (i) { return i.id === id; });
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) { removeFromCart(id); return; }
  renderCart();
}

function removeFromCart(id) {
  cart = cart.filter(function (i) { return i.id !== id; });
  renderCart();
}

function clearCart() {
  if (!cart.length) return;
  cart = [];
  renderCart();
  safeToast('Cart cleared', 'info');
}

function renderCart() {
  var listEl   = document.getElementById('cart-items-list');
  var badgeEl  = document.getElementById('cart-badge-count');
  if (!listEl) return;

  if (!cart.length) {
    listEl.innerHTML =
      '<div class="cart-empty-state" style="text-align:center;padding:32px 16px;color:var(--text-dim);">' +
        '<div style="font-size:32px;margin-bottom:8px;">&#128722;</div>' +
        '<p style="font-weight:600;font-size:14px;margin-bottom:4px;">Your cart is empty</p>' +
        '<p style="font-size:12px;">Click menu items on the left to start billing</p>' +
      '</div>';
    if (badgeEl) badgeEl.textContent = '0';
    setText('cart-subtotal', rupee(0));
    setText('cart-tax',      rupee(0));
    setText('cart-parcel',   rupee(0));
    setText('cart-total',    rupee(0));
    return;
  }

  var subtotal = 0, qty = 0, html = '';
  cart.forEach(function (it) {
    var sub = it.price * it.qty;
    subtotal += sub;
    qty += it.qty;
    html +=
      '<div class="cart-item-row">' +
        '<div class="cart-item-info">' +
          '<div class="cart-item-name">' + it.name + '</div>' +
          '<div class="cart-item-unit-price">' + rupee(it.price) + ' each</div>' +
        '</div>' +
        '<div class="cart-item-stepper">' +
          '<button type="button" class="btn-stepper" onclick="updateQty(' + it.id + ', -1)">-</button>' +
          '<span class="stepper-val">' + it.qty + '</span>' +
          '<button type="button" class="btn-stepper" onclick="updateQty(' + it.id + ', 1)">+</button>' +
        '</div>' +
        '<div class="cart-item-subtotal">' + rupee(sub) + '</div>' +
        '<button type="button" class="btn-item-delete" onclick="removeFromCart(' + it.id + ')">&times;</button>' +
      '</div>';
  });
  listEl.innerHTML = html;

  var tax    = calculateCartTax(subtotal);
  var parcel = getParcelCharge();
  var total  = Math.round(subtotal + tax + parcel);

  if (badgeEl) badgeEl.textContent = String(qty);
  setText('cart-subtotal', rupee(subtotal));
  setText('cart-tax',      rupee(tax));
  setText('cart-parcel',   rupee(parcel));
  setText('cart-total',    rupee(total));
}

/* ==================== filters ==================== */
function filterCategory(catId, btn) {
  currentCategory = catId;
  document.querySelectorAll('.cat-pill').forEach(function (b) { b.classList.remove('active'); });
  if (btn) btn.classList.add('active');
  filterMenuItems();
}
function toggleVegFilter(btn) {
  vegOnlyFilter = !vegOnlyFilter;
  if (btn) btn.classList.toggle('active', vegOnlyFilter);
  filterMenuItems();
}
function filterMenuItems() {
  var q = (getText('pos-search') || '').toLowerCase().trim();
  document.querySelectorAll('.pos-item-card').forEach(function (card) {
    var name = (card.getAttribute('data-name') || '').toLowerCase();
    var sku  = (card.getAttribute('data-sku')  || '').toLowerCase();
    var cat  = card.getAttribute('data-category');
    var veg  = card.getAttribute('data-veg') === 'true';
    var ok = (!q || name.indexOf(q) !== -1 || sku.indexOf(q) !== -1) &&
             (currentCategory === 'all' || cat === currentCategory) &&
             (!vegOnlyFilter || veg);
    card.style.display = ok ? 'flex' : 'none';
  });
}

/* ==================== KOT ==================== */
function shouldPrintKitchenKOT() {
  var c = document.getElementById('kitchen-kot-print');
  return !!(c && c.checked);
}
async function printKOT() {
  if (!cart.length) { safeToast('Add items to cart first!', 'warning'); return; }
  var payload = {
    order_type: getText('pos-order-type') || 'dine-in',
    table_id: getText('pos-table-select') ? parseInt(getText('pos-table-select'), 10) : null,
    customer_name: getText('pos-cust-name') || null,
    customer_phone: getText('pos-cust-phone') || null,
    items: cart.map(function (i) { return { menu_item_id: i.id, quantity: i.qty }; }),
  };
  try {
    var res = await fetch('/orders/api', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      var err = await res.json().catch(function () { return {}; });
      throw new Error(err.detail || 'Order failed');
    }
    var order = await res.json();
    safeToast('Order ' + order.order_number + ' created', 'success');
    window.open('/orders/kot-html/' + order.id, '_blank', 'width=380,height=500');
    clearCart();
  } catch (e) { safeToast(e.message, 'error'); }
}

/* ==================== checkout modal ==================== */
function openCheckoutModal() {
  if (!cart.length) { safeToast('Your cart is empty!', 'warning'); return; }

  var kotCb = document.getElementById('kitchen-kot-print');
  if (kotCb) kotCb.checked = true;

  var subtotal = 0;
  cart.forEach(function (i) { subtotal += i.price * i.qty; });
  var tax    = calculateCartTax(subtotal);
  var parcel = getParcelCharge();
  var total  = Math.round(subtotal + tax + parcel);

  setText('modal-subtotal', rupee(subtotal));
  setText('modal-tax',      rupee(tax));
  setText('modal-tax-label','Tax / GST (' + getTaxPercent() + '%):');
  setText('modal-parcel',   rupee(parcel));
  setVal ('modal-discount', 0);
  setText('modal-grand-total', rupee(total));

  setVal('cash-tendered', total);
  updateCashChange();
  updateUpiQr(total);

  selectPaymentMethod('cash');
  safeOpenModal('payment-modal');
}

function closePaymentModal() { safeCloseModal('payment-modal'); }

function selectPaymentMethod(method, btn) {
  selectedPaymentMethod = method;
  document.querySelectorAll('.payment-tab-btn').forEach(function (b) { b.classList.remove('active'); });
  if (btn) btn.classList.add('active');

  var show = function (id, on) {
    var el = document.getElementById(id);
    if (el) el.style.display = on ? 'block' : 'none';
  };
  show('payment-cash-section', method === 'cash');
  show('payment-upi-section',  method === 'upi');
  show('payment-card-section', method === 'card');
}

function updatePaymentCalculations() {
  var subtotal = 0;
  cart.forEach(function (i) { subtotal += i.price * i.qty; });
  var tax      = calculateCartTax(subtotal);
  var parcel   = getParcelCharge();
  var discount = Math.max(0, parseFloat(getText('modal-discount')) || 0);
  var total    = Math.max(0, Math.round(subtotal + tax + parcel - discount));
  setText('modal-grand-total', rupee(total));
  updateCashChange();
  updateUpiQr(total);
}

function setCashTender(val) {
  var totalTxt = (document.getElementById('modal-grand-total') || {}).textContent || '\u20b90';
  var total = parseFloat(totalTxt.replace('\u20b9', '')) || 0;
  setVal('cash-tendered', val === 'exact' ? total : val);
  updateCashChange();
}

function updateCashChange() {
  var totalTxt = (document.getElementById('modal-grand-total') || {}).textContent || '\u20b90';
  var total = parseFloat(totalTxt.replace('\u20b9', '')) || 0;
  var tendered = parseFloat(getText('cash-tendered')) || 0;
  setText('cash-change-due', rupee(Math.max(0, tendered - total)));
}

function updateUpiQr(amount) {
  // QR is fully controlled by Settings — just refresh it here
  try {
    if (typeof window.loadUpiQrFromSettings === 'function') {
      window.loadUpiQrFromSettings();
    }
  } catch (e) { console.warn('[pos] updateUpiQr:', e); }
}

/* ==================== settle & bill ==================== */

/* ============================================================
   Send KOT to the local print server (127.0.0.1:9111).
   Silently does nothing if the server isn't running.
   ============================================================ */
async function sendKOTToPrintServer(orderData) {
  try {
    // Is the print server online?
    var status = await fetch('/printers/status').then(function (r) { return r.json(); });
    if (!status.online || !status.printers || !status.printers.length) {
      console.log('[print] server offline or no printers — skipping');
      return;
    }

    // Send to every kitchen printer that starts with "kot"
    var kots = status.printers.filter(function (n) { return n.indexOf('kot') === 0; });
    var bill = status.printers.filter(function (n) { return n === 'bill'; })[0] || null;

    var payload = {
      order_number: orderData.order_number || ('#' + orderData.order_id),
      order_type: orderData.order_type || 'dine-in',
      table: orderData.table || null,
      time_str: new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }),
      notes: orderData.notes || null,
      items: orderData.items || [],
    };

    var jobs = kots.map(function (name) {
      return fetch('/printers/print-kot', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({}, payload, { printer: name })),
      });
    });

    await Promise.all(jobs).catch(function (e) { console.warn('[print] KOT error', e); });
    console.log('[print] KOT sent to', kots.length, 'printer(s)');
  } catch (e) {
    console.warn('[print] server unavailable:', e.message);
  }
}

async function processPaymentAndBill() {
  var btn = document.getElementById('btn-confirm-payment');
  if (btn) btn.disabled = true;
  var receiptWindow = null;

  try {
    if (!cart.length) throw new Error('Add products before generating a bill');

    var orderType     = getText('pos-order-type') || 'dine-in';
    var tableId       = getText('pos-table-select') || null;
    var customerName  = getText('pos-cust-name') || null;
    var customerPhone = getText('pos-cust-phone') || null;
    var discount      = Math.max(0, parseFloat(getText('modal-discount')) || 0);
    var cardRef       = getText('card-ref') || null;
    var tendered      = parseFloat(getText('cash-tendered')) || 0;
    var totalTxt      = (document.getElementById('modal-grand-total') || {}).textContent || '\u20b90';
    var amountDue     = parseFloat(totalTxt.replace('\u20b9', '')) || 0;

    if (selectedPaymentMethod === 'cash' && tendered < amountDue) {
      throw new Error('Cash received is less than the bill total');
    }

    var orderPayload = {
      order_type: orderType,
      table_id: orderType === 'dine-in' && tableId ? parseInt(tableId, 10) : null,
      customer_name: customerName ? customerName.trim() : null,
      customer_phone: customerPhone ? customerPhone.trim() : null,
      items: cart.map(function (i) { return { menu_item_id: i.id, quantity: i.qty }; }),
    };

    var checkoutPayload = {
      order: orderPayload,
      discount: discount,
      parcel_charge: getParcelCharge(),
      payment_method: selectedPaymentMethod,
      reference: cardRef,
    };

    receiptWindow = window.open('about:blank', '_blank', 'width=380,height=600');

    var res = await fetch('/bills/api/checkout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(checkoutPayload),
    });

    if (!res.ok) {
      var err = await res.json().catch(function () { return {}; });
      throw new Error(err.detail || 'Checkout failed');
    }
    var bill = await res.json();

    safeCloseModal('payment-modal');
    safeToast('Bill ' + bill.bill_number + ' generated!', 'success');

    // fire-and-forget KOT to kitchen printers
    sendKOTToPrintServer({
      order_id: bill.order_id,
      order_number: bill.order_number,
      order_type: orderType,
      table: tableId ? getText('pos-table-select') : null,
      items: cart.map(function (i) { return { item_name: i.name, quantity: i.qty }; }),
    });

    if (receiptWindow) receiptWindow.location.href = '/bills/receipt-html/' + bill.id;
    if (shouldPrintKitchenKOT()) window.open('/orders/kot-html/' + bill.order_id, '_blank', 'width=380,height=500');

    clearCart();
    setVal('pos-cust-name', '');
    setVal('pos-cust-phone', '');
    var parcelReset = document.getElementById('parcel-charge-select');
    if (parcelReset) { parcelReset.value = '0'; renderCart(); }
  } catch (e) {
    if (receiptWindow && !receiptWindow.closed) receiptWindow.close();
    safeToast(e.message, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

/* ==================== init ==================== */
document.addEventListener('DOMContentLoaded', function () {
  console.log('[pos.js] DOM ready');
  renderCart();

  document.querySelectorAll('.pos-item-card').forEach(function (card) {
    card.addEventListener('click', function () {
      addToCart(
        Number(card.dataset.itemId),
        card.dataset.name,
        Number(card.dataset.price),
        card.dataset.veg === 'true'
      );
    });
  });

  var searchInput = document.getElementById('pos-search');
  if (searchInput) searchInput.addEventListener('input', filterMenuItems);

  var parcelSel = document.getElementById('parcel-charge-select');
  if (parcelSel) parcelSel.addEventListener('change', renderCart);

  var discountInput = document.getElementById('modal-discount');
  if (discountInput) discountInput.addEventListener('input', updatePaymentCalculations);

  var cashInput = document.getElementById('cash-tendered');
  if (cashInput) cashInput.addEventListener('input', updateCashChange);

  var confirmBtn = document.getElementById('btn-confirm-payment');
  if (confirmBtn) confirmBtn.addEventListener('click', function (e) {
    e.preventDefault(); processPaymentAndBill();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'F9') { e.preventDefault(); openCheckoutModal(); }
    if (e.key === 'F2') { e.preventDefault(); if (searchInput) searchInput.focus(); }
  });
});

/* ==================== expose to window ==================== */
window.addToCart               = addToCart;
window.updateQty               = updateQty;
window.removeFromCart          = removeFromCart;
window.clearCart               = clearCart;
window.renderCart              = renderCart;
window.filterCategory          = filterCategory;
window.toggleVegFilter         = toggleVegFilter;
window.filterMenuItems         = filterMenuItems;
window.printKOT                = printKOT;
window.openCheckoutModal       = openCheckoutModal;
window.closePaymentModal       = closePaymentModal;
window.selectPaymentMethod     = selectPaymentMethod;
window.updatePaymentCalculations = updatePaymentCalculations;
window.setCashTender           = setCashTender;
window.updateCashChange        = updateCashChange;
window.updateUpiQr             = updateUpiQr;
window.processPaymentAndBill   = processPaymentAndBill;
