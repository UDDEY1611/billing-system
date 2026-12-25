/**
 * UH Billing System — Menu Controller (clean v1)
 */
console.log('[menu.js] loaded');

/* ==================== image helpers ==================== */
async function uploadMenuImage() {
  var fileEl = document.getElementById('item-image-file');
  var urlEl  = document.getElementById('item-image-url');
  if (!fileEl || !fileEl.files || !fileEl.files[0]) {
    return urlEl ? (urlEl.value || null) : null;
  }
  var fd = new FormData();
  fd.append('file', fileEl.files[0]);
    var r = await fetch('/menu/api/upload-image', { method: 'POST', body: fd, credentials: 'same-origin' });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.detail || 'Image upload failed');
  if (urlEl) urlEl.value = d.image_url;
  return d.image_url;
}

function wireImageControls() {
  var fileEl   = document.getElementById('item-image-file');
  var urlEl    = document.getElementById('item-image-url');
  var prevWrap = document.getElementById('item-image-preview');
  var prevImg  = document.getElementById('item-image-preview-img');
  var clearBtn = document.getElementById('item-image-clear');
  if (!fileEl) return;

  fileEl.addEventListener('change', function () {
    if (!fileEl.files || !fileEl.files[0]) return;
    var reader = new FileReader();
    reader.onload = function (e) {
      if (prevImg) prevImg.src = e.target.result;
      if (prevWrap) prevWrap.style.display = 'block';
    };
    reader.readAsDataURL(fileEl.files[0]);
  });

  if (clearBtn) {
    clearBtn.addEventListener('click', function () {
      if (urlEl) urlEl.value = '';
      fileEl.value = '';
      if (prevWrap) prevWrap.style.display = 'none';
      if (prevImg) prevImg.src = '';
    });
  }
}

function setImagePreview(url) {
  var prevWrap = document.getElementById('item-image-preview');
  var prevImg  = document.getElementById('item-image-preview-img');
  var urlEl    = document.getElementById('item-image-url');
  var fileEl   = document.getElementById('item-image-file');
  if (urlEl) urlEl.value = url || '';
  if (fileEl) fileEl.value = '';
  if (url && prevImg && prevWrap) { prevImg.src = url; prevWrap.style.display = 'block'; }
  else if (prevWrap) { prevWrap.style.display = 'none'; }
}

/* ==================== modal helpers ==================== */
function openMenuModal() {
  var m = document.getElementById('menu-modal');
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
}
function closeMenuModal() {
  var m = document.getElementById('menu-modal');
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
}
// also expose under the standard names other pages use
window.openModal = window.openModal || function (id) {
  var m = document.getElementById(id);
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
};
window.closeModal = window.closeModal || function (id) {
  var m = document.getElementById(id);
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
};

/* ==================== open Add / Edit ==================== */
function openAddMenuModal() {
  var idEl = document.getElementById('menu-item-id');
  var form = document.getElementById('menu-item-form');
  if (idEl) idEl.value = '';
  if (form) form.reset();
  setImagePreview('');
  var t = document.getElementById('menu-modal-title');
  if (t) t.textContent = 'Add Menu Item';
  openMenuModal();
}

async function openEditMenuModal(id) {
  try {
    var res = await fetch('/menu/api/' + id);
    if (!res.ok) throw new Error('Menu item not found');
    var item = await res.json();

    document.getElementById('menu-item-id').value = item.id;
    document.getElementById('item-name').value = item.name || '';
    document.getElementById('item-category').value = item.category_id || '';
    document.getElementById('item-price').value = item.price || 0;
    document.getElementById('item-cost').value = item.cost_price || 0;
    document.getElementById('item-sku').value = item.sku || '';
    document.getElementById('item-prep').value = item.preparation_time || 0;
    var veg = document.getElementById('item-veg');
    if (veg) veg.checked = !!item.is_veg;
    var avail = document.getElementById('item-available');
    if (avail) avail.checked = item.is_available !== false;
    document.getElementById('item-desc').value = item.description || '';
    setImagePreview(item.image_url || '');

    var t = document.getElementById('menu-modal-title');
    if (t) t.textContent = 'Edit Menu Item';
    openMenuModal();
  } catch (e) {
    if (typeof showToast === 'function') showToast(e.message, 'error');
    else alert(e.message);
  }
}

/* ==================== save ==================== */
async function saveMenuItem(e) {
  if (e && e.preventDefault) e.preventDefault();
  console.log('[menu] saveMenuItem called');

  try {
    // 1) upload image first (optional)
    var imageUrl;
    try { imageUrl = await uploadMenuImage(); }
    catch (imgErr) {
      console.error('[menu] image upload failed:', imgErr);
      if (typeof showToast === 'function') showToast('Image upload failed: ' + imgErr.message, 'error');
      else alert('Image upload failed: ' + imgErr.message);
      return;
    }

    // 2) gather values
    var gv = function (id) { var el = document.getElementById(id); return el ? el.value : ''; };
    var gc = function (id) { var el = document.getElementById(id); return el ? el.checked : false; };
    var gcTrue = function (id) { var el = document.getElementById(id); return el ? el.checked : true; };

    var id     = gv('menu-item-id');
    var name   = (gv('item-name') || '').trim();
    var price  = parseFloat(gv('item-price')) || 0;
    var catRaw = gv('item-category');

    if (!name)  { alert('Item name is required'); return; }
    if (price <= 0) { alert('Price must be greater than 0'); return; }

    var payload = {
      name: name,
      category_id: catRaw ? parseInt(catRaw, 10) : null,
      price: price,
      cost_price: parseFloat(gv('item-cost')) || 0,
      sku: (gv('item-sku') || '').trim() || null,
      preparation_time: parseInt(gv('item-prep'), 10) || 0,
      is_veg: gc('item-veg'),
      is_available: gcTrue('item-available'),
      description: (gv('item-desc') || '').trim() || null,
      image_url: imageUrl,
    };
    console.log('[menu] payload:', payload);

    var url    = id ? ('/menu/api/' + id) : '/menu/api';
    var method = id ? 'PUT' : 'POST';

    var res  = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    console.log('[menu] response status:', res.status);

    var data = await res.json().catch(function () { return {}; });

    if (!res.ok) {
      var msg = data.detail || data.message || ('Save failed (' + res.status + ')');
      console.error('[menu] save failed:', msg, data);
      alert('Save failed: ' + (typeof msg === 'string' ? msg : JSON.stringify(msg)));
      return;
    }

    console.log('[menu] saved OK:', data);
    if (typeof showToast === 'function') showToast('Item "' + name + '" saved', 'success');
    closeMenuModal();
    setTimeout(function () { window.location.reload(); }, 500);
  } catch (err) {
    console.error('[menu] save crashed:', err);
    alert('Save crashed: ' + err.message);
  }
}

/* ==================== toggle availability ==================== */
async function toggleItemAvailability(id, input) {
  try {
    var res = await fetch('/menu/api/' + id + '/toggle', { method: 'PATCH' });
    if (!res.ok) throw new Error('Failed to toggle availability');
    var data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Item is now ' + (data.is_available ? 'Available' : 'Unavailable'), 'info');
    }
  } catch (err) {
    if (input) input.checked = !input.checked;
    if (typeof showToast === 'function') showToast(err.message, 'error');
  }
}

/* ==================== delete ==================== */
async function deleteMenuItem(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-menu-id="' + id + '"]') ||
            document.querySelector('#menu-row-' + id) ||
            document.querySelector('tr[data-id="' + id + '"]');
  var name = 'item #' + id;
  if (row) {
    var el = row.querySelector('.item-name, td:nth-child(2), td:nth-child(3), strong');
    if (el) name = el.textContent.trim();
  }
  if (!confirm('Delete "' + name + '"?')) return;

  try {
    var res = await fetch('/menu/api/' + id, { method: 'DELETE' });
    var result = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error((result && (result.detail || result.message)) || ('Delete failed: ' + res.status));

    if (result.archived) {
      if (typeof showToast === 'function') showToast(name + ' archived (has past orders)', 'info');
      if (row) { row.style.opacity = '0.4'; setTimeout(function(){ row.style.display = 'none'; }, 1200); }
    } else {
      if (typeof showToast === 'function') showToast('Deleted ' + name, 'success');
      if (row) row.remove();
    }
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ==================== search ==================== */
function searchMenuItems() {
  var q = (document.getElementById('menu-search-input') || {}).value || '';
  q = q.toLowerCase().trim();
  var cat = (document.getElementById('menu-cat-filter') || {}).value || 'all';
  document.querySelectorAll('#menu-table-body tr').forEach(function (row) {
    var txt = row.textContent.toLowerCase();
    var rowCat = row.getAttribute('data-category');
    var ok = (!q || txt.indexOf(q) !== -1) && (cat === 'all' || rowCat === cat);
    row.style.display = ok ? '' : 'none';
  });
}

/* ==================== BIND ON LOAD ==================== */
document.addEventListener('DOMContentLoaded', function () {
  console.log('[menu] DOM ready — binding');

  // Image input change -> preview
  wireImageControls();

  // Form submit -> saveMenuItem (replaces inline onsubmit)
  var form = document.getElementById('menu-item-form');
  if (form) {
    form.removeAttribute('onsubmit');
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      e.stopPropagation();
      console.log('[menu] form submit event');
      saveMenuItem(e);
    });
    console.log('[menu] form bound');
  } else {
    console.warn('[menu] #menu-item-form not found');
  }

  // Save button — extra click binding so it works even if the form's
  // submit event doesn't fire on some mobile browsers
  var saveBtn = document.getElementById('btn-save-menu-item');
  if (saveBtn) {
    saveBtn.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      console.log('[menu] save button clicked');
      saveMenuItem(e);
    });
    console.log('[menu] save button bound');
  } else {
    console.warn('[menu] #btn-save-menu-item not found');
  }
});

/* ==================== expose to window ==================== */
window.openAddMenuModal       = openAddMenuModal;
window.openEditMenuModal      = openEditMenuModal;
window.saveMenuItem           = saveMenuItem;
window.toggleItemAvailability = toggleItemAvailability;
window.deleteMenuItem         = deleteMenuItem;
window.searchMenuItems        = searchMenuItems;
window.uploadMenuImage        = uploadMenuImage;
window.wireImageControls      = wireImageControls;
window.setImagePreview        = setImagePreview;
