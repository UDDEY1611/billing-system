
(function(){
  var deferred = null;
  var buttons = [];

  window.addEventListener('beforeinstallprompt', function(e){
    e.preventDefault();
    deferred = e;
    buttons.forEach(function(b){ b.style.display = 'inline-flex'; });
  });

  window.addEventListener('appinstalled', function(){
    buttons.forEach(function(b){
      b.disabled = true;
      b.textContent = 'Installed';
    });
    deferred = null;
  });

  function isStandalone(){
    return window.matchMedia('(display-mode: standalone)').matches ||
           window.navigator.standalone === true;
  }
  function isIOS(){
    return /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream;
  }

  function showIOSHelp(){
    var m = document.getElementById('ios-modal');
    if(m) m.classList.add('on');
  }

  document.addEventListener('DOMContentLoaded', function(){
    buttons = Array.prototype.slice.call(document.querySelectorAll('.pwa-install'));
    if(isStandalone()){
      buttons.forEach(function(b){ b.style.display='none'; });
      return;
    }
    buttons.forEach(function(b){
      // On non-iOS, hide until we get the beforeinstallprompt event
      // On iOS, show straight away because the event never fires
      if(isIOS()) b.style.display='inline-flex';
      b.addEventListener('click', function(){
        if(isIOS()){
          showIOSHelp();
          return;
        }
        if(!deferred){
          showIOSHelp();
          return;
        }
        deferred.prompt();
        deferred.userChoice.then(function(res){
          if(res.outcome==='accepted'){
            buttons.forEach(function(x){ x.style.display='none'; });
          }
          deferred = null;
        });
      });
    });

    var closeBtn = document.getElementById('ios-close');
    var modal    = document.getElementById('ios-modal');
    if(closeBtn && modal){
      closeBtn.addEventListener('click', function(){ modal.classList.remove('on'); });
      modal.addEventListener('click', function(e){ if(e.target===modal) modal.classList.remove('on'); });
    }
  });
})();
