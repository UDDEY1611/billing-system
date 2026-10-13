(() => {
  const installButton = document.getElementById('install-app-button');
  const feedback = document.getElementById('install-app-feedback');
  if (!installButton || !feedback) return;

  let installPrompt = null;
  const standalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;

  function showFeedback(message) {
    feedback.textContent = message;
    feedback.hidden = false;
  }

  if (standalone) {
    installButton.textContent = 'Installed';
    installButton.disabled = true;
    showFeedback('UH Billing System is installed on this device.');
  }

  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    installPrompt = event;
  });

  window.addEventListener('appinstalled', () => {
    installPrompt = null;
    installButton.textContent = 'Installed';
    installButton.disabled = true;
    showFeedback('UH Billing System is installed on this device.');
  });

  installButton.addEventListener('click', async () => {
    if (installPrompt) {
      installPrompt.prompt();
      const choice = await installPrompt.userChoice;
      installPrompt = null;
      showFeedback(choice.outcome === 'accepted'
        ? 'UH Billing System is being installed.'
        : 'Installation was cancelled. You can try again from your browser menu.');
      return;
    }

    if (!window.isSecureContext) {
      showFeedback('Install requires a secure HTTPS connection. Open the HTTPS version of UH Billing System on this device.');
      return;
    }

    const userAgent = navigator.userAgent;
    const isAppleMobile = /iPhone|iPad|iPod/i.test(userAgent) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    if (isAppleMobile) {
      showFeedback('In Safari, tap Share, then choose Add to Home Screen.');
    } else if (/Android/i.test(userAgent)) {
      showFeedback('Open your browser menu and choose Install app or Add to Home Screen.');
    } else {
      showFeedback('In Chrome or Edge, use the install icon in the address bar or choose Install UH Billing System from the browser menu.');
    }
  });

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      showFeedback('Install from your browser menu when this site is served over HTTPS or localhost.');
    });
  }
})();