
/* ==================== image upload ==================== */
async function uploadMenuImage() {
  var fileEl = document.getElementById('item-image-file');
  var urlEl  = document.getElementById('item-image-url');
  if (!fileEl || !fileEl.files || !fileEl.files[0]) {
    return urlEl ? (urlEl.value || null) : null;   // unchanged
  }
  var fd = new FormData();
  fd.append('file', fileEl.files[0]);
  var r = await fetch('/menu/api/upload-image', { method: 'POST', body: fd });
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

  if (!fileEl || !urlEl) return;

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
      urlEl.value = '';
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
  if (url && prevImg && prevWrap) {
    prevImg.src = url;
    prevWrap.style.display = 'block';
  } else if (prevWrap) {
    prevWrap.style.display = 'none';
  }
}

/**
 * UH Billing System — Menu Management Controller
 */

function openAddMenuModal() {
  document.getElementById('menu-item-id').value = '';
  document.getElementById('menu-item-form').reset();
  document.getElementById('menu-modal-title').textContent = '➕ Add Menu Item';
  openModal('menu-modal');
}

async function openEditMenuModal(id) {
  try {
    const res = await fetch(`/menu/api/${id}`);
    if (!res.ok) throw new Error('Menu item not found');
    const item = await res.json();

    document.getElementById('menu-item-id').value = item.id;
    document.getElementById('item-name').value = item.name;
    document.getElementById('item-category').value = item.category_id || '';
    document.getElementById('item-price').value = item.price;
    document.getElementById('item-cost').value = item.cost_price || 0;
    document.getElementById('item-sku').value = item.sku || '';
    document.getElementById('item-prep').value = item.preparation_time || 0;
    document.getElementById('item-veg').checked = item.is_veg;
    document.getElementById('item-available').checked = item.is_available;
    document.getElementById('item-desc').value = item.description || '';

    document.getElementById('menu-modal-title').textContent = '✏️ Edit Menu Item';
    openModal('menu-modal');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function saveMenuItem(e) {
  // Upload the chosen image first (if any) and store its URL in the hidden field
  try { if (typeof uploadMenuImage === 'function') await uploadMenuImage(); }
  catch (e) { alert('Image upload failed: ' + e.message); return; }

  e.preventDefault();
  const id = document.getElementById('menu-item-id').value;
  const payload = {
    name: document.getElementById('item-name').value.trim(),
    category_id: parseInt(document.getElementById('item-category').value) || null,
    price: parseFloat(document.getElementById('item-price').value) || 0,
    cost_price: parseFloat(document.getElementById('item-cost').value) || 0,
    sku: document.getElementById('item-sku').value.trim() || null,
    preparation_time: parseInt(document.getElementById('item-prep').value) || 0,
    is_veg: document.getElementById('item-veg').checked,
    is_available: document.getElementById('item-available').checked,
    description: document.getElementById('item-desc').value.trim() || null,
    image_url: (document.getElementById('item-image-url') || {}).value || null,
  };

  try {
    const url = id ? `/menu/api/${id}` : '/menu/api';
    const method = id ? 'PUT' : 'POST';

    const res = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to save menu item');
    }

    showToast(`Menu item ${id ? 'updated' : 'added'} successfully!`, 'success');
    closeModal('menu-modal');
    setTimeout(() => window.location.reload(), 800);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function toggleItemAvailability(id, input) {
  try {
    const res = await fetch(`/menu/api/${id}/toggle`, { method: 'PATCH' });
    if (!res.ok) throw new Error('Failed to toggle availability');
    const data = await res.json();
    showToast(`Item is now ${data.is_available ? 'Available' : 'Unavailable'}`, 'info');
  } catch (err) {
    input.checked = !input.checked;
    showToast(err.message, 'error');
  }
}

async function deleteMenuItem(id) {
  id = parseInt(id, 10);

  var row = document.querySelector('[data-menu-id="' + id + '"]') ||
            document.querySelector('#menu-row-' + id) ||
            document.querySelector('tr[data-id="' + id + '"]');
  var name = 'item #' + id;
  if (row) {
    var nameEl = row.querySelector('.item-name, td:nth-child(2), td:nth-child(3), strong');
    if (nameEl) name = nameEl.textContent.trim();
  }

  if (!confirm('Delete "' + name + '"?')) return;

  try {
    var res = await fetch('/menu/api/' + id, { method: 'DELETE' });
    var result = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      throw new Error((result && (result.detail || result.message)) || ('Delete failed: ' + res.status));
    }

    if (result.archived) {
      // Item has order history — server marked it unavailable instead of deleting.
      if (typeof showToast === 'function') {
        showToast(name + ' archived (has past orders) — hidden from POS', 'info');
      }
      if (row) {
        row.style.opacity = '0.4';
        row.style.textDecoration = 'line-through';
        var badge = document.createElement('span');
        badge.textContent = ' ARCHIVED';
        badge.style.cssText = 'background:#6b7280;color:#fff;font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;margin-left:8px;';
        if (row.firstElementChild) row.firstElementChild.appendChild(badge);
        // hide the Delete button so it can't be clicked twice
        var delBtn = row.querySelector('[onclick*="deleteMenuItem"]');
        if (delBtn) { delBtn.disabled = true; delBtn.style.opacity = '0.4'; delBtn.style.cursor = 'not-allowed'; }
      }
      // also hide it from the visible list after a short pause
      setTimeout(function () { if (row) row.style.display = 'none'; }, 1500);
    } else {
      if (typeof showToast === 'function') showToast('Deleted ' + name, 'success');
      if (row) row.remove();
    }
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}


function searchMenuItems() {
  const query = (document.getElementById('menu-search-input')?.value || '').toLowerCase().trim();
  const cat = document.getElementById('menu-cat-filter')?.value || 'all';
  const rows = document.querySelectorAll('#menu-table-body tr');

  rows.forEach((row) => {
    const text = row.textContent.toLowerCase();
    const rowCat = row.getAttribute('data-category');
    const matchesSearch = !query || text.includes(query);
    const matchesCat = cat === 'all' || rowCat === cat;

    if (matchesSearch && matchesCat) {
      row.style.display = '';
    } else {
      row.style.display = 'none';
    }
  });
}


/* expose to window for inline onclick */
if (typeof openAddMenuModal === 'function') window.openAddMenuModal = openAddMenuModal;
if (typeof openEditMenuModal === 'function') window.openEditMenuModal = openEditMenuModal;
if (typeof saveMenuItem === 'function') window.saveMenuItem = saveMenuItem;
if (typeof toggleItemAvailability === 'function') window.toggleItemAvailability = toggleItemAvailability;
if (typeof deleteMenuItem === 'function') window.deleteMenuItem = deleteMenuItem;
if (typeof searchMenuItems === 'function') window.searchMenuItems = searchMenuItems;

window.uploadMenuImage = uploadMenuImage;
window.wireImageControls = wireImageControls;
window.setImagePreview = setImagePreview;


document.addEventListener('DOMContentLoaded', function() {
  if (typeof wireImageControls === 'function') wireImageControls();
});
