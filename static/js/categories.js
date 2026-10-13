/**
 * UH Billing System — Categories Controller (clean v4)
 */
console.log('[categories.js v4] loaded');

function openModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.add('active'); m.style.display = 'flex'; }
}
function closeModal(id) {
  var m = document.getElementById(id);
  if (m) { m.classList.remove('active'); m.style.display = 'none'; }
}

/* ==================== upload image helper ==================== */
async function uploadCategoryImage() {
  var fileEl = document.getElementById('category-image-file');
  var urlEl  = document.getElementById('category-image-url');
  if (!fileEl || !fileEl.files || !fileEl.files[0]) {
    return urlEl ? (urlEl.value || null) : null;
  }
  var fd = new FormData();
  fd.append('file', fileEl.files[0]);
  var r = await fetch('/categories/api/upload-image', { method: 'POST', body: fd });
  var d = await r.json().catch(function () { return {}; });
  if (!r.ok) throw new Error(d.detail || 'Image upload failed');
  if (urlEl) urlEl.value = d.image_url;
  return d.image_url;
}

function wireCategoryImageControls() {
  var fileEl   = document.getElementById('category-image-file');
  var urlEl    = document.getElementById('category-image-url');
  var prevWrap = document.getElementById('category-image-preview');
  var prevImg  = document.getElementById('category-image-preview-img');
  var clearBtn = document.getElementById('category-image-clear');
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

  if (clearBtn) clearBtn.addEventListener('click', function () {
    urlEl.value = ''; fileEl.value = '';
    if (prevWrap) prevWrap.style.display = 'none';
    if (prevImg) prevImg.src = '';
  });
}

function setCategoryImagePreview(url) {
  var prevWrap = document.getElementById('category-image-preview');
  var prevImg  = document.getElementById('category-image-preview-img');
  var urlEl    = document.getElementById('category-image-url');
  var fileEl   = document.getElementById('category-image-file');
  if (urlEl) urlEl.value = url || '';
  if (fileEl) fileEl.value = '';
  if (url && prevImg && prevWrap) { prevImg.src = url; prevWrap.style.display = 'block'; }
  else if (prevWrap) prevWrap.style.display = 'none';
}

/* ==================== Add / Edit modal ==================== */
function openAddCategoryModal() {
  var idEl = document.getElementById('category-id');
  var form = document.getElementById('category-form');
  if (idEl) idEl.value = '';
  if (form) form.reset();
  setCategoryImagePreview('');
  var t = document.getElementById('category-modal-title');
  if (t) t.textContent = 'Add Category';
  openModal('category-modal');
}

function editCategory(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-category-id="' + id + '"]') ||
            document.getElementById('category-row-' + id);
  if (!row) { console.warn('[categories] row not found for', id); return; }

  function txt(sel) {
    var el = row.querySelector(sel);
    var v = el ? el.textContent.trim() : '';
    return v === '—' ? '' : v;
  }

  document.getElementById('category-id').value = id;
  document.getElementById('category-name').value = txt('.cat-name');
  document.getElementById('category-desc').value = txt('.cat-desc');
  setCategoryImagePreview(txt('.cat-image-src') || '');
  var t = document.getElementById('category-modal-title');
  if (t) t.textContent = 'Edit Category: ' + txt('.cat-name');
  openModal('category-modal');
}

/* ==================== Save ==================== */
async function saveCategory(e) {
  e.preventDefault();

  try { await uploadCategoryImage(); }
  catch (err) { alert('Image upload failed: ' + err.message); return; }

  var id   = (document.getElementById('category-id').value || '').trim();
  var name = (document.getElementById('category-name').value || '').trim();
  var desc = (document.getElementById('category-desc').value || '').trim();
  if (!name) { alert('Category name is required'); return; }

  var payload = {
    name: name,
    description: desc || null,
    image_url: (document.getElementById('category-image-url') || {}).value || null,
  };

  var url    = id ? ('/categories/api/' + id) : '/categories/api';
  var method = id ? 'PUT' : 'POST';

  try {
    var res  = await fetch(url, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) throw new Error((data && (data.detail || data.message)) || ('Save failed: ' + res.status));
    if (typeof showToast === 'function') showToast('Category "' + name + '" saved', 'success');
    closeModal('category-modal');
    setTimeout(function () { window.location.reload(); }, 500);
  } catch (err) {
    if (typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ==================== Delete ==================== */
async function deleteCategory(id) {
  id = parseInt(id, 10);
  var row = document.querySelector('tr[data-category-id="' + id + '"]') ||
            document.getElementById('category-row-' + id);
  var name = 'category #' + id;
  if (row) {
    var el = row.querySelector('.cat-name');
    if (el) name = el.textContent.trim();
  }
  if (!confirm('Delete "' + name + '"? This cannot be undone.')) return;

  try {
    var res = await fetch('/categories/api/' + id, { method: 'DELETE' });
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

/* ==================== expose to window ==================== */
window.openModal               = openModal;
window.closeModal              = closeModal;
window.uploadCategoryImage     = uploadCategoryImage;
window.wireCategoryImageControls = wireCategoryImageControls;
window.setCategoryImagePreview = setCategoryImagePreview;
window.openAddCategoryModal    = openAddCategoryModal;
window.editCategory            = editCategory;
window.saveCategory            = saveCategory;
window.deleteCategory          = deleteCategory;

document.addEventListener('DOMContentLoaded', function () {
  if (typeof wireCategoryImageControls === 'function') wireCategoryImageControls();
});
