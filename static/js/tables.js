/**
 * UH Billing System — Tables Controller (v4)
 */
console.log('[tables.js v4] loaded');

function openModal(id){
  var m=document.getElementById(id);
  if(m){m.classList.add('active');m.style.display='flex';}
}
function closeModal(id){
  var m=document.getElementById(id);
  if(m){m.classList.remove('active');m.style.display='none';}
}

function openAddTableModal(){
  document.getElementById('table-id').value='';
  document.getElementById('table-form').reset();
  document.getElementById('table-modal-title').textContent='Add Dining Table';
  openModal('table-modal');
}

/* editTable now only needs the id — reads the rest from the DOM */
function editTable(id){
  id = parseInt(id, 10);
  var card = document.getElementById('table-card-' + id);
  if(!card){ console.warn('[tables] no card for id', id); return; }
  var numEl = card.querySelector('.table-card-number');
  var num   = numEl ? numEl.textContent.trim() : '';
  var meta  = card.querySelector('.table-card-meta');
  var cap   = 2, loc = '';
  if(meta){
    var m1 = meta.textContent.match(/(\d+)\s*seats/);
    if(m1) cap = parseInt(m1[1], 10);
    var m2 = meta.textContent.split('·')[1];
    if(m2) loc = m2.replace(/[^\w\s\-]/g,'').trim();
  }
  document.getElementById('table-id').value = id;
  document.getElementById('table-num').value = num;
  document.getElementById('table-cap').value = cap;
  document.getElementById('table-loc').value = loc;
  document.getElementById('table-modal-title').textContent = 'Edit Table ' + num;
  openModal('table-modal');
}

async function saveTable(e){
  e.preventDefault();
  var id  = (document.getElementById('table-id').value || '').trim();
  var num = (document.getElementById('table-num').value || '').trim();
  var cap = parseInt(document.getElementById('table-cap').value, 10);
  var loc = (document.getElementById('table-loc').value || '').trim() || 'Main Hall';

  if(!num){ alert('Table number is required'); return; }
  if(!cap || cap < 1){ alert('Capacity must be at least 1'); return; }

  var payload = { table_number: String(num), capacity: cap, location: loc };
  var url    = id ? ('/tables/api/' + id) : '/tables/api';
  var method = id ? 'PUT' : 'POST';

  try{
    var res  = await fetch(url, { method: method, headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    var data = await res.json().catch(function(){return {};});
    if(!res.ok) throw new Error((data && (data.detail || data.message)) || ('Save failed: ' + res.status));
    if(typeof showToast === 'function') showToast('Table ' + num + ' saved!', 'success');
    closeModal('table-modal');
    setTimeout(function(){ window.location.reload(); }, 500);
  }catch(err){
    if(typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

async function setTableStatus(tableId, status){
  if(!status) return;
  try{
    var res = await fetch('/tables/api/' + tableId + '/status', {
      method: 'PATCH',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({status: status}),
    });
    var data = await res.json().catch(function(){return {};});
    if(!res.ok) throw new Error((data && (data.detail || data.message)) || ('Status update failed: ' + res.status));
    if(typeof showToast === 'function') showToast('Table status → ' + status, 'info');
    setTimeout(function(){ window.location.reload(); }, 400);
  }catch(err){
    if(typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

async function assignTableStaff(tableId, staffId){
  try{
    var res=await fetch('/orders/api/staff/tables/'+tableId+'/assignment',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({staff_user_id:staffId?parseInt(staffId,10):null})});
    var data=await res.json().catch(function(){return {};});
    if(!res.ok)throw new Error(data.detail||'Table assignment failed');
    if(typeof showToast==='function')showToast('Table assigned to staff','success');
  }catch(err){if(typeof showToast==='function')showToast(err.message,'error');else alert(err.message);}
}

/* deleteTable now only needs the id — reads the number from the DOM */
async function deleteTable(id){
  id = parseInt(id, 10);
  var card = document.getElementById('table-card-' + id);
  var num = '';
  if(card){
    var numEl = card.querySelector('.table-card-number');
    if(numEl) num = numEl.textContent.trim();
  }
  if(!confirm('Delete Table ' + (num || ('#'+id)) + '? This cannot be undone.')) return;

  try{
    var res = await fetch('/tables/api/' + id, { method: 'DELETE' });
    if(!res.ok){
      var data = await res.json().catch(function(){return {};});
      throw new Error((data && (data.detail || data.message)) || ('Delete failed: ' + res.status));
    }
    if(typeof showToast === 'function') showToast('Deleted Table ' + (num || ('#'+id)), 'success');
    if(card) card.remove();
    setTimeout(function(){ window.location.reload(); }, 400);
  }catch(err){
    if(typeof showToast === 'function') showToast(err.message, 'error');
    else alert(err.message);
  }
}

/* ==== expose to window — inline onclick can always find these ==== */
window.openAddTableModal = openAddTableModal;
window.editTable         = editTable;
window.saveTable         = saveTable;
window.setTableStatus    = setTableStatus;
window.deleteTable       = deleteTable;
window.openModal         = openModal;
window.closeModal        = closeModal;
