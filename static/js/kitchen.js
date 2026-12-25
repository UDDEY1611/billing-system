(function(){
  'use strict';
  var list=document.getElementById('kitchen-orders'), message=document.getElementById('kitchen-status');
  function esc(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function render(orders){
    if(!orders.length){list.innerHTML='';message.textContent='No active kitchen orders.';return;}
    message.textContent=orders.length+' active order'+(orders.length===1?'':'s')+' · refreshes every 5 seconds';
    list.innerHTML=orders.map(function(o){
      var items=(o.items||[]).map(function(i){var next={pending:'preparing',preparing:'ready'}[i.status];
        var button=next?'<button class="btn btn-primary" data-item="'+i.id+'" data-status="'+next+'">'+(next==='ready'?'Mark ready':'Start preparing')+'</button>':'';
        return '<li><strong>'+esc(i.quantity)+' ×</strong> '+esc(i.name)+' <span class="badge badge-info">'+esc(i.status)+'</span>'+(i.notes?'<div>'+esc(i.notes)+'</div>':'')+button+'</li>';}).join('');
      return '<article class="kitchen-card"><h3>'+esc(o.kot_number||o.order_number)+'</h3><div class="kitchen-meta">'+esc(o.order_type)+(o.table_number?' · Table '+esc(o.table_number):'')+' · '+esc(o.created_at)+'</div><ul class="kitchen-items">'+items+'</ul>'+(o.notes?'<p><strong>Notes:</strong> '+esc(o.notes)+'</p>':'')+'<div class="kitchen-actions"><a class="btn btn-secondary" target="_blank" rel="noopener" href="/orders/kot-html/'+encodeURIComponent(o.id)+'?width=80">Print KOT</a></div></article>';
    }).join('');
  }
  async function load(){try{var r=await fetch('/orders/api/kitchen',{credentials:'same-origin',headers:{Accept:'application/json'}});if(!r.ok)throw new Error('Kitchen orders could not be loaded ('+r.status+').');render(await r.json());}catch(e){message.textContent=e.message;message.className='kitchen-error';}}
  list.addEventListener('click',async function(e){var b=e.target.closest('[data-item]');if(!b)return;b.disabled=true;try{var r=await fetch('/orders/api/items/'+encodeURIComponent(b.dataset.item)+'/status',{method:'PATCH',credentials:'same-origin',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify({status:b.dataset.status})});var x=await r.json();if(!r.ok)throw new Error(x.detail||'Status update failed');await load();}catch(err){message.textContent=err.message;b.disabled=false;}});
  document.getElementById('kitchen-refresh').addEventListener('click',load);load();window.setInterval(function(){if(!document.hidden)load();},5000);
}());
