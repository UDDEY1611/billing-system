/**
 * UH Billing System — POS Terminal Controller (clean v2)
 */
console.log('[pos.js v2] loaded');

/* ==================== state ==================== */
var cart = [];
var currentCategory = 'all';
var vegOnlyFilter = false;
var selectedPaymentMethod = 'cash';
var currentCheckoutKey = null;

function escHtml(v) {
  var d = document.createElement('div');
  d.textContent = v == null ? '' : String(v);
  return d.innerHTML;
}
function newIdempotencyKey() {
  if (window.crypto && typeof window.crypto.randomUUID === 'function') {
    return window.crypto.randomUUID();
  }
  return 'pos-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10);
}

/* ==================== helpers ==================== */
function getTaxPercent() {
  var v = Number(document.body.dataset.taxPercent);
  return (isFinite(v) && v >= 0) ? v : 5;
}
function getParcelCharge() {
  var el = document.getElementById('parcel-charge-select');
  return el ? (parseFloat(el.value) || 0) : 0;
}
function toMinorUnits(value) {
  var amount = Number(value);
  return isFinite(amount) ? Math.round(amount * 100) : 0;
}
function fromMinorUnits(value) {
  return value / 100;
}
function calculateCartTaxMinor(subtotalMinor) {
  return Math.round(subtotalMinor * getTaxPercent() / 100);
}
function rupeeMinor(value) {
  return '\u20b9' + fromMinorUnits(value).toFixed(2);
}
function rupee(n) {
  return rupeeMinor(toMinorUnits(n));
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

function toggleMobileCart(open) {
  if (!window.matchMedia('(max-width: 900px)').matches) return;
  var shouldOpen = typeof open === 'boolean' ? open : !document.body.classList.contains('pos-cart-open');
  document.body.classList.toggle('pos-cart-open', shouldOpen);
  var trigger = document.getElementById('mobile-cart-toggle');
  if (trigger) trigger.setAttribute('aria-expanded', shouldOpen ? 'true' : 'false');
}

function updateMobileCartSummary(totalMinor, quantity) {
  var count = document.getElementById('mobile-cart-count');
  var total = document.getElementById('mobile-cart-total');
  if (count) count.textContent = String(quantity || 0);
  if (total) total.textContent = rupeeMinor(totalMinor || 0);
}

/* ==================== cart ==================== */
function addToCart(id, name, price, isVeg) {
  currentCheckoutKey = null;
  var existing = cart.find(function (i) { return i.id === id; });
  if (existing) existing.qty += 1;
  else cart.push({ id: id, name: name, price: parseFloat(price) || 0, qty: 1, isVeg: !!isVeg, notes: '' });
  renderCart();
  safeToast('Added ' + name, 'info');
}

function updateQty(id, delta) {
  currentCheckoutKey = null;
  var item = cart.find(function (i) { return i.id === id; });
  if (!item) return;
  item.qty += delta;
  if (item.qty <= 0) { removeFromCart(id); return; }
  renderCart();
}

function removeFromCart(id) {
  currentCheckoutKey = null;
  cart = cart.filter(function (i) { return i.id !== id; });
  renderCart();
}

function clearCart() {
  currentCheckoutKey = null;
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
    updateMobileCartSummary(0, 0);
    return;
  }

  var subtotalMinor = 0, qty = 0, html = '';
  var readOnly = !!window.POS_EXISTING_ORDER;
  cart.forEach(function (it) {
    var unitMinor = toMinorUnits(it.price);
    var subMinor = unitMinor * it.qty;
    subtotalMinor += subMinor;
    qty += it.qty;
    html +=
      '<div class="cart-item-row">' +
        '<div class="cart-item-info">' +
          '<div class="cart-item-name">' + escHtml(it.name) + '</div>' +
          '<div class="cart-item-unit-price">' + rupeeMinor(unitMinor) + ' each</div>' +
          (window.POS_STAFF_MODE ? '<label class="cart-item-note-label">Kitchen note <textarea class="cart-item-note" data-item-notes="' + parseInt(it.id, 10) + '" rows="2" maxlength="500" placeholder="No onion, less spicy…">' + escHtml(it.notes || '') + '</textarea></label>' : '') +
        '</div>' +
        (readOnly ? '<div class="cart-item-stepper"><span class="stepper-val">Qty ' + parseInt(it.qty, 10) + '</span></div>' : '<div class="cart-item-stepper">' +
          '<button type="button" class="btn-stepper" onclick="updateQty(' + parseInt(it.id, 10) + ', -1)">-</button>' +
          '<span class="stepper-val">' + parseInt(it.qty, 10) + '</span>' +
        '<button type="button" class="btn-stepper" onclick="updateQty(' + parseInt(it.id, 10) + ', 1)">+</button></div>') +
        '<div class="cart-item-subtotal">' + rupeeMinor(subMinor) + '</div>' +
        (readOnly ? '' : '<button type="button" class="btn-item-delete" onclick="removeFromCart(' + parseInt(it.id, 10) + ')">&times;</button>') +
      '</div>';
  });
  listEl.innerHTML = html;

  var taxMinor = calculateCartTaxMinor(subtotalMinor);
  var parcelMinor = toMinorUnits(getParcelCharge());
  var totalMinor = subtotalMinor + taxMinor + parcelMinor;

  if (badgeEl) badgeEl.textContent = String(qty);
  setText('cart-subtotal', rupeeMinor(subtotalMinor));
  setText('cart-tax',      rupeeMinor(taxMinor));
  setText('cart-parcel',   rupeeMinor(parcelMinor));
  setText('cart-total',    rupeeMinor(totalMinor));
  updateMobileCartSummary(totalMinor, qty);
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
  if (window.POS_STAFF_MODE && !getText('pos-table-select')) {
    safeToast('Select a table before sending the KOT.', 'warning');
    return;
  }
  var payload = {
    order_type: getText('pos-order-type') || 'dine-in',
    table_id: getText('pos-table-select') ? parseInt(getText('pos-table-select'), 10) : null,
    customer_name: getText('pos-cust-name') || null,
    customer_phone: getText('pos-cust-phone') || null,
    items: cart.map(function (i) { return { menu_item_id: i.id, quantity: i.qty, notes: i.notes || null }; }),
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
    toggleMobileCart(false);
  } catch (e) { safeToast(e.message, 'error'); }
}

/* ==================== checkout modal ==================== */
function openCheckoutModal() {
  if (!cart.length) { safeToast('Your cart is empty!', 'warning'); return; }
  toggleMobileCart(false);

  var kotCb = document.getElementById('kitchen-kot-print');
  if (kotCb) kotCb.checked = true;

  var subtotalMinor = cart.reduce(function (sum, item) {
    return sum + toMinorUnits(item.price) * item.qty;
  }, 0);
  var taxMinor = calculateCartTaxMinor(subtotalMinor);
  var parcelMinor = toMinorUnits(getParcelCharge());
  var totalMinor = subtotalMinor + taxMinor + parcelMinor;

  setText('modal-subtotal', rupeeMinor(subtotalMinor));
  setText('modal-tax',      rupeeMinor(taxMinor));
  setText('modal-tax-label','Tax / GST (' + getTaxPercent() + '%):');
  setText('modal-parcel',   rupeeMinor(parcelMinor));
  setVal ('modal-discount', 0);
  setText('modal-grand-total', rupeeMinor(totalMinor));

  setVal('cash-tendered', fromMinorUnits(totalMinor));
  updateCashChange();
  updateUpiQr(fromMinorUnits(totalMinor));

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
  var subtotalMinor = cart.reduce(function (sum, item) {
    return sum + toMinorUnits(item.price) * item.qty;
  }, 0);
  var taxMinor = calculateCartTaxMinor(subtotalMinor);
  var parcelMinor = toMinorUnits(getParcelCharge());
  var discountMinor = Math.max(0, toMinorUnits(parseFloat(getText('modal-discount')) || 0));
  var totalMinor = Math.max(0, subtotalMinor + taxMinor + parcelMinor - discountMinor);
  setText('modal-grand-total', rupeeMinor(totalMinor));
  updateCashChange();
  updateUpiQr(fromMinorUnits(totalMinor));
}

function setCashTender(val) {
  var totalTxt = (document.getElementById('modal-grand-total') || {}).textContent || '\u20b90';
  var total = fromMinorUnits(toMinorUnits(parseFloat(totalTxt.replace('\u20b9', '')) || 0));
  setVal('cash-tendered', val === 'exact' ? total : val);
  updateCashChange();
}

function updateCashChange() {
  var totalTxt = (document.getElementById('modal-grand-total') || {}).textContent || '\u20b90';
  var totalMinor = toMinorUnits(parseFloat(totalTxt.replace('\u20b9', '')) || 0);
  var tenderedMinor = toMinorUnits(parseFloat(getText('cash-tendered')) || 0);
  setText('cash-change-due', rupeeMinor(Math.max(0, tenderedMinor - totalMinor)));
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
  if (btn) {
    if (btn.disabled) return;
    btn.disabled = true;
  }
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

    if (!currentCheckoutKey) currentCheckoutKey = newIdempotencyKey();

    var checkoutPayload = {
      order: orderPayload,
      existing_order_id: window.POS_EXISTING_ORDER ? window.POS_EXISTING_ORDER.id : null,
      discount: discount,
      parcel_charge: getParcelCharge(),
      payment_method: selectedPaymentMethod,
      reference: cardRef,
      idempotency_key: currentCheckoutKey,
    };

    receiptWindow = window.open('about:blank', '_blank', 'width=380,height=600');

    var res = await fetch('/bills/api/checkout', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Idempotency-Key': currentCheckoutKey,
      },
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

    if (receiptWindow) receiptWindow.location.href = '/bills/receipt-html/' + bill.id + '?autoprint=1';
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
  if (window.POS_EXISTING_ORDER) {
    cart = (window.POS_EXISTING_ORDER.items || []).map(function (item) {
      return { id: Number(item.id), name: item.name, price: Number(item.price) || 0, qty: Number(item.qty) || 1, isVeg: false };
    });
    var orderType = document.getElementById('pos-order-type');
    var table = document.getElementById('pos-table-select');
    if (orderType) orderType.value = 'dine-in';
    if (table) table.value = String(window.POS_EXISTING_ORDER.table_id || '');
  }
  renderCart();

  var cartItems = document.getElementById('cart-items-list');
  if (cartItems) cartItems.addEventListener('input', function (event) {
    var noteField = event.target.closest('[data-item-notes]');
    if (!noteField) return;
    var item = cart.find(function (entry) { return entry.id === Number(noteField.dataset.itemNotes); });
    if (item) item.notes = noteField.value.slice(0, 500);
  });

  var mobileCartToggle = document.getElementById('mobile-cart-toggle');
  var cartBackdrop = document.getElementById('pos-cart-backdrop');
  if (mobileCartToggle) mobileCartToggle.addEventListener('click', function () { toggleMobileCart(); });
  if (cartBackdrop) cartBackdrop.addEventListener('click', function () { toggleMobileCart(false); });
  if (window.POS_EXISTING_ORDER) toggleMobileCart(true);
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') toggleMobileCart(false);
  });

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
