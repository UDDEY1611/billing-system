(function () {
  'use strict';
  var list = document.getElementById('running-orders-list');
  var message = document.getElementById('running-orders-message');
  var tableList = document.getElementById('assigned-tables');
  var historyList = document.getElementById('staff-history');
  var cancellationList = document.getElementById('cancellation-queue');
  var staffView = document.body.dataset.staffView === 'true';
  var canBill = document.body.dataset.canBill === 'true';
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  async function api(url, options) {
    var r = await fetch(url, Object.assign({credentials:'same-origin', headers:{'Content-Type':'application/json','Accept':'application/json'}}, options || {}));
    var data = await r.json().catch(function(){return {};});
    if (!r.ok) throw new Error(data.detail || 'Request failed'); return data;
  }
  function renderTables(rows) {
    if (!tableList) return;
    tableList.innerHTML = rows.length ? rows.map(function(t) {
      var occupied = t.status === 'occupied';
      return '<article class="running-order-card"><div class="running-order-heading"><h2>Table '+esc(t.table_number)+'</h2><span class="badge '+(occupied?'badge-warning':'badge-success')+'">'+(occupied?'Occupied':'Available')+'</span></div>'+
        '<div class="running-order-actions" style="margin-top:12px"><a class="btn btn-secondary" href="/orders/pos?table_id='+encodeURIComponent(t.id)+'">Open table in POS</a></div></article>';
    }).join('') : '<p class="running-empty">No tables are assigned to you. Ask a manager to assign a table.</p>';
  }
  function render(orders) {
    message.textContent = orders.length ? orders.length + (staffView ? ' active table orders.' : ' orders in the cashier queue.') : (staffView ? 'No active table orders.' : 'No orders waiting for cashier.');
    list.innerHTML = orders.map(function(o) {
      var items = (o.items || []).map(function(i) {
        var action = staffView && i.status === 'ready' ? '<button class="btn btn-secondary" data-serve="'+i.id+'">Mark served</button>' : '';
        if (staffView && o.handover_status !== 'cashier_queue') action += '<button class="btn btn-secondary" data-correct="'+i.id+'" data-qty="'+esc(i.quantity)+'" data-notes="'+esc(i.notes||'')+'">Correct</button>';
        return '<li><strong>'+esc(i.quantity)+' ×</strong> '+esc(i.name)+' <span class="badge badge-info">'+esc(i.status)+'</span>'+(i.notes?'<div class="running-order-meta">'+esc(i.notes)+'</div>':'')+action+'</li>';
      }).join('');
      var bill = canBill ? '<a class="btn btn-primary" href="/orders/pos?existing_order_id='+encodeURIComponent(o.id)+'">Review & bill</a><button class="btn btn-secondary" data-return="'+o.id+'">Return for correction</button>' : '';
      var handover = staffView && o.items.every(function(i){return i.status==='served';}) ? '<button class="btn btn-primary" data-handover="'+o.id+'">Send to cashier</button>' : '';
      var cancelRequest = staffView ? '<button class="btn btn-secondary" data-cancel-request="'+o.id+'">Request cancellation</button>' : '';
      var returned = o.return_reason ? '<p class="running-order-update">Returned for correction: '+esc(o.return_reason)+'</p>' : '';
      return '<article class="running-order-card"><div class="running-order-heading"><div><h2>Table '+esc(o.table_number||'—')+'</h2><div class="running-order-meta">'+esc(o.kot_number||o.order_number)+' · '+esc(o.created_at)+'</div></div><span class="badge badge-info">'+esc(o.status)+'</span></div>'+returned+'<ul class="running-order-items">'+items+'</ul><div class="running-order-actions">'+handover+cancelRequest+bill+'</div></article>';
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
      render(result[0]); renderTables(result[1]);
    } catch (e) { message.textContent = e.message; message.style.color = '#ef4444'; }
  }
  document.addEventListener('click', async function(e) {
    var serve = e.target.closest('[data-serve]'); var hand = e.target.closest('[data-handover]'); var ret = e.target.closest('[data-return]'); var correct=e.target.closest('[data-correct]'); var cancelReq=e.target.closest('[data-cancel-request]'); var cancelReview=e.target.closest('[data-cancel-review]');
    try {
      if (serve) await api('/orders/api/items/'+serve.dataset.serve+'/status', {method:'PATCH',body:JSON.stringify({status:'served'})});
      if (correct) { var qty=window.prompt('Correct quantity',correct.dataset.qty); if(qty===null)return; var notes=window.prompt('Item notes / customization',correct.dataset.notes); if(notes===null)return; await api('/orders/api/items/'+correct.dataset.correct,{method:'PATCH',body:JSON.stringify({quantity:qty,notes:notes})}); }
      if (hand) await api('/orders/api/'+hand.dataset.handover+'/handover', {method:'POST'});
      if (ret) { var reason = window.prompt('Reason for returning this order to staff?'); if (!reason) return; await api('/orders/api/'+ret.dataset.return+'/return',{method:'POST',body:JSON.stringify({reason:reason})}); }
      if (cancelReq) { var why=window.prompt('Reason for cancellation request?'); if(!why)return; await api('/orders/api/'+cancelReq.dataset.cancelRequest+'/cancellation-request',{method:'POST',body:JSON.stringify({reason:why})}); }
      if (cancelReview) await api('/orders/api/cancellation-requests/'+cancelReview.dataset.cancelReview+'/review',{method:'POST',body:JSON.stringify({decision:cancelReview.dataset.decision})});
      if (serve || hand || ret || correct || cancelReq) await load(); if(cancelReview) await loadCancellations();
    } catch (err) { window.alert(err.message); }
  });
  var start = document.getElementById('shift-start'); var end = document.getElementById('shift-end');
  if (start) start.addEventListener('click', function(){api('/orders/api/staff/shift/start',{method:'POST'}).then(load).catch(function(e){alert(e.message);});});
  if (end) end.addEventListener('click', function(){api('/orders/api/staff/shift/end',{method:'POST'}).then(load).catch(function(e){alert(e.message);});});
  var historyButton = document.getElementById('history-load'); if (historyButton) historyButton.addEventListener('click',loadHistory);
  var staffSelect=document.getElementById('history-staff'); if(staffSelect)api('/orders/api/staff/list').then(function(rows){rows.forEach(function(s){var opt=document.createElement('option');opt.value=s.id;opt.textContent=s.name;staffSelect.appendChild(opt);});}).catch(function(){});
  load(); loadHistory(); loadCancellations(); window.setInterval(function(){if(!document.hidden){load();loadCancellations();}},5000);
}());
