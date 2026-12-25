(function () {
  'use strict';
  var list = document.getElementById('running-orders-list');
  var message = document.getElementById('running-orders-message');
  var tableList = document.getElementById('assigned-tables');
  var historyList = document.getElementById('staff-history');
  var cancellationList = document.getElementById('cancellation-queue');
  var feedback = document.getElementById('workflow-feedback');
  var staffView = document.body.dataset.staffView === 'true';
  var canBill = document.body.dataset.canBill === 'true';
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  async function api(url, options) {
    var r = await fetch(url, Object.assign({credentials:'same-origin', headers:{'Content-Type':'application/json','Accept':'application/json'}}, options || {}));
    var data = await r.json().catch(function(){return {};});
    if (!r.ok) throw new Error(data.detail || 'Request failed'); return data;
  }
  function announce(text, isError) {
    if (!feedback) { message.textContent = text; return; }
    feedback.textContent = text;
    feedback.className = 'staff-flash' + (isError ? ' is-error' : ' is-success');
  }
  function kitchenLabel(status) {
    return ({pending:'Waiting for kitchen', preparing:'Preparing', ready:'Ready to serve', served:'Served'})[status] || status;
  }
  function renderTables(rows) {
    if (!tableList) return;
    tableList.innerHTML = rows.length ? rows.map(function(t) {
      var occupied = t.status === 'occupied';
      return '<article class="running-order-card"><div class="running-order-heading"><h2>Table '+esc(t.table_number)+'</h2><span class="badge '+(occupied?'badge-warning':'badge-success')+'">'+(occupied?'Occupied':'Available')+'</span></div>'+
        '<p class="running-order-meta" style="margin-top:8px">'+(occupied?'In service':'Ready for a new order')+'</p>'+
        '<div class="running-order-actions"><a class="btn btn-primary" href="/orders/pos?table_id='+encodeURIComponent(t.id)+'">'+(occupied?'Add items':'Start order')+'</a></div></article>';
    }).join('') : '<p class="running-empty">No tables are assigned to you. Ask a manager to assign a table.</p>';
  }
  function render(orders) {
    message.textContent = orders.length ? orders.length + (staffView ? ' active table orders.' : ' orders in the cashier queue.') : (staffView ? 'No active table orders.' : 'No orders waiting for cashier.');
    list.innerHTML = orders.map(function(o) {
      var items = (o.items || []).map(function(i) {
        var action = staffView && i.status === 'ready' ? '<button class="btn btn-secondary" data-serve="'+i.id+'">Mark served</button>' : '';
        var edit = staffView && o.handover_status !== 'cashier_queue' ? '<details class="staff-inline-edit"><summary>Edit item</summary><div class="staff-edit-fields"><label>Quantity<input type="number" min="1" max="1000" step="1" value="'+esc(i.quantity)+'" data-edit-qty="'+i.id+'"></label><label>Kitchen note<textarea rows="2" maxlength="500" placeholder="No onion, less spicy…" data-edit-notes="'+i.id+'">'+esc(i.notes||'')+'</textarea></label><div class="staff-edit-actions"><button class="btn btn-primary" type="button" data-save-correct="'+i.id+'">Save changes</button><button class="btn btn-secondary" type="button" data-close-edit>Cancel</button></div></div></details>' : '';
        return '<li><div><strong>'+esc(i.quantity)+' × '+esc(i.name)+'</strong> <span class="badge badge-info">'+esc(kitchenLabel(i.status))+'</span></div>'+(i.notes?'<div class="running-order-meta">Note: '+esc(i.notes)+'</div>':'')+'<div class="running-order-actions">'+action+'</div>'+edit+'</li>';
      }).join('');
      var bill = canBill ? '<a class="btn btn-primary" href="/orders/pos?existing_order_id='+encodeURIComponent(o.id)+'">Review & bill</a><button class="btn btn-secondary" data-return="'+o.id+'">Return for correction</button>' : '';
      var handover = staffView && o.items.every(function(i){return i.status==='served';}) ? '<button class="btn btn-primary" data-handover="'+o.id+'">Send to cashier</button>' : '';
      var cancelRequest = staffView ? '<details class="staff-inline-edit"><summary>Request cancellation</summary><div class="staff-reason-form"><label>Reason for manager approval<textarea rows="2" maxlength="500" placeholder="Tell the manager why this order should be cancelled" data-cancel-reason="'+o.id+'"></textarea></label><button class="btn btn-secondary" type="button" data-send-cancel="'+o.id+'">Send request</button></div></details>' : '';
      var returnForm = canBill ? '<details class="staff-inline-edit"><summary>Return to staff</summary><div class="staff-reason-form"><label>Reason<textarea rows="2" maxlength="500" placeholder="What needs correcting?" data-return-reason="'+o.id+'"></textarea></label><button class="btn btn-secondary" type="button" data-send-return="'+o.id+'">Return order</button></div></details>' : '';
      var returned = o.return_reason ? '<p class="running-order-update">Returned for correction: '+esc(o.return_reason)+'</p>' : '';
      var servedCount = (o.items||[]).filter(function(i){return i.status==='served';}).length;
      var progress = staffView ? '<div class="running-order-meta" style="margin-top:8px">'+servedCount+' of '+(o.items||[]).length+' items served</div>' : '';
      return '<article class="running-order-card"><div class="running-order-heading"><div><h2>Table '+esc(o.table_number||'—')+'</h2><div class="running-order-meta">'+esc(o.kot_number||o.order_number)+' · '+esc(o.created_at)+'</div></div><span class="badge badge-info">'+esc(o.handover_status==='returned'?'Needs correction':o.status)+'</span></div>'+progress+returned+'<ul class="running-order-items">'+items+'</ul><div class="running-order-actions">'+handover+bill+'</div>'+cancelRequest+returnForm+'</article>';
    }).join('');
  }
  async function loadHistory() {
    if (!historyList) return;
    var from = document.getElementById('history-from').value, to = document.getElementById('history-to').value;
    var qs = new URLSearchParams(); if (from) qs.set('date_from',from); if (to) qs.set('date_to',to);
    var staffSelect=document.getElementById('history-staff'); if(staffSelect&&staffSelect.value)qs.set('staff_id',staffSelect.value);
    try {
      var rows = await api('/orders/api/staff/history?'+qs.toString());
      historyList.innerHTML = rows.length ? rows.map(function(o){
        return '<article class="running-order-card"><div class="running-order-heading"><div><h2>Table '+esc(o.table_number||'—')+'</h2><div class="running-order-meta">'+esc(o.order_number)+' · '+esc(o.staff_name)+' · '+esc(o.created_at)+'</div></div><span class="badge badge-info">'+esc(o.billing_status)+' / '+esc(o.payment_status)+'</span></div><ul class="running-order-items">'+(o.items||[]).map(function(i){return '<li>'+esc(i.quantity)+' × '+esc(i.name)+(i.notes?' · '+esc(i.notes):'')+'</li>';}).join('')+'</ul><strong>Total: ₹'+Number(o.total_amount||0).toFixed(2)+'</strong></article>';
      }).join('') : '<p class="running-empty">No orders for this date range.</p>';
    } catch(e) { historyList.textContent = e.message; }
  }
  async function loadCancellations() {
    if (!cancellationList) return;
    try { var rows=await api('/orders/api/cancellation-requests'); cancellationList.innerHTML=rows.length?rows.map(function(r){return '<article class="running-order-card"><h3>'+esc(r.order_number||('Order #'+r.order_id))+'</h3><p>'+esc(r.reason)+'</p><div class="running-order-actions"><button class="btn btn-primary" data-cancel-review="'+r.id+'" data-decision="approve">Approve</button><button class="btn btn-secondary" data-cancel-review="'+r.id+'" data-decision="reject">Reject</button></div></article>';}).join(''):'<p class="running-empty">No cancellation requests awaiting review.</p>'; } catch(e) { cancellationList.textContent=e.message; }
  }
  async function load() {
    try {
      var result = await Promise.all([api('/orders/api/running'), staffView ? api('/orders/api/staff/tables') : Promise.resolve([])]);
      if (!list.querySelector('details[open]')) render(result[0]);
      renderTables(result[1]);
    } catch (e) { message.textContent = e.message; message.style.color = '#ef4444'; }
  }
  document.addEventListener('click', async function(e) {
    var serve = e.target.closest('[data-serve]'); var hand = e.target.closest('[data-handover]'); var correct=e.target.closest('[data-save-correct]'); var cancelReq=e.target.closest('[data-send-cancel]'); var ret=e.target.closest('[data-send-return]'); var closeEdit=e.target.closest('[data-close-edit]'); var cancelReview=e.target.closest('[data-cancel-review]');
    try {
      if (serve) await api('/orders/api/items/'+serve.dataset.serve+'/status', {method:'PATCH',body:JSON.stringify({status:'served'})});
      if (correct) { var itemId=correct.dataset.saveCorrect; var editCard=correct.closest('.staff-edit-fields'); var qty=editCard.querySelector('[data-edit-qty="'+itemId+'"]').value; var notes=editCard.querySelector('[data-edit-notes="'+itemId+'"]').value; if(!qty||Number(qty)<1){announce('Quantity must be at least 1.',true);return;} await api('/orders/api/items/'+itemId,{method:'PATCH',body:JSON.stringify({quantity:qty,notes:notes})}); correct.closest('details').open=false; announce('Item updated. Kitchen status reset to pending.'); }
      if (hand) await api('/orders/api/'+hand.dataset.handover+'/handover', {method:'POST'});
      if (ret) { var returnReason=ret.closest('.staff-reason-form').querySelector('[data-return-reason]').value.trim(); if(!returnReason){announce('Add a reason before returning the order.',true);return;} await api('/orders/api/'+ret.dataset.sendReturn+'/return',{method:'POST',body:JSON.stringify({reason:returnReason})}); ret.closest('details').open=false; }
      if (cancelReq) { var why=cancelReq.closest('.staff-reason-form').querySelector('[data-cancel-reason]').value.trim(); if(!why){announce('Add a reason for the manager.',true);return;} await api('/orders/api/'+cancelReq.dataset.sendCancel+'/cancellation-request',{method:'POST',body:JSON.stringify({reason:why})}); cancelReq.closest('details').open=false; announce('Cancellation request sent to the manager.'); }
      if (cancelReview) await api('/orders/api/cancellation-requests/'+cancelReview.dataset.cancelReview+'/review',{method:'POST',body:JSON.stringify({decision:cancelReview.dataset.decision})});
      if (closeEdit) { closeEdit.closest('details').open=false; return; }
      if (serve || hand || ret || correct || cancelReq) await load(); if(cancelReview) await loadCancellations();
      if (hand) announce('Order sent to the cashier.');
      if (ret) announce('Order returned to staff with the reason.');
    } catch (err) { announce(err.message,true); }
  });
  var start = document.getElementById('shift-start'); var end = document.getElementById('shift-end');
  if (start) start.addEventListener('click', function(){api('/orders/api/staff/shift/start',{method:'POST'}).then(function(){announce('Shift started.');}).catch(function(e){announce(e.message,true);});});
  if (end) end.addEventListener('click', function(){api('/orders/api/staff/shift/end',{method:'POST'}).then(function(summary){announce('Shift ended · '+summary.tables_handled+' tables · '+summary.orders_completed+' orders completed.');}).catch(function(e){announce(e.message,true);});});
  var historyButton = document.getElementById('history-load'); if (historyButton) historyButton.addEventListener('click',loadHistory);
  var staffSelect=document.getElementById('history-staff'); if(staffSelect)api('/orders/api/staff/list').then(function(rows){rows.forEach(function(s){var opt=document.createElement('option');opt.value=s.id;opt.textContent=s.name;staffSelect.appendChild(opt);});}).catch(function(){});
  load(); loadHistory(); loadCancellations(); window.setInterval(function(){if(!document.hidden){load();loadCancellations();}},5000);
}());
