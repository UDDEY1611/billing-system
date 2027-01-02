(function () {
  'use strict';
  var root = document.getElementById('bizflow-ai');
  if (!root) return;
  var launcher = document.getElementById('bizflow-ai-launcher');
  var greeting = document.getElementById('bizflow-ai-greeting');
  var greetingDismiss = document.getElementById('bizflow-ai-greeting-dismiss');
  var panel = document.getElementById('bizflow-ai-panel');
  var closeButton = document.getElementById('bizflow-ai-close');
  var clearButton = document.getElementById('bizflow-ai-clear');
  var messages = document.getElementById('bizflow-ai-messages');
  var welcome = messages.querySelector('[data-welcome="true"]');
  var prompts = document.getElementById('bizflow-ai-prompts');
  var form = document.getElementById('bizflow-ai-form');
  var input = document.getElementById('bizflow-ai-question');
  var sendButton = document.getElementById('bizflow-ai-send');
  var role = String(root.dataset.role || 'guest').toLowerCase();
  var authenticated = root.dataset.authenticated === 'true';
  var page = String(root.dataset.page || window.location.pathname || '');
  var historyKey = authenticated ? 'bizflow-ai:' + root.dataset.userId + ':' + role : '';
  var chatEntries = [];
  var supportEmail = 'Uddeykoamer1611@gmail.com';
  var path = page.toLowerCase();
  var greetingTimer;
  var panelCloseTimer;
  var greetingStorageKey = 'bizflow-ai-greeting-dismissed';

  var examples = path.indexOf('/login') === 0 || path.indexOf('/register') === 0
    ? ['How does Bizflow work?', 'What is Bizflow useful for?', 'How do roles and access work?']
    : path.indexOf('/dashboard') === 0
      ? ['Explain today’s sales', 'What needs attention today?', 'Summarize open orders']
      : path.indexOf('/reports') === 0
        ? ['Summarize this report', 'Explain the sales trend', 'What changed this week?']
        : path.indexOf('/inventory/expenses') === 0
          ? ['Summarize this week’s expenses', 'How much was spent today?', 'Explain expense trends']
        : path.indexOf('/inventory') === 0
          ? ['Which stock is low?', 'What should I reorder?', 'Summarize inventory']
          : path.indexOf('/customers') === 0
            ? ['Summarize customer activity', 'Who are the top customers?', 'Explain loyalty activity']
            : path.indexOf('/staff') === 0 || path.indexOf('/settings') === 0
              ? (role === 'manager' || role === 'admin' || role === 'owner'
                ? ['Summarize staff shifts', 'Show active table assignments', 'What approvals are pending?']
                : ['What work is assigned to me?', 'Summarize my recent activity'])
              : path.indexOf('/orders/staff') === 0
                ? ['What orders are assigned to me?', 'What needs attention?', 'Summarize my recent activity']
              : path.indexOf('/bills') === 0 || path.indexOf('/payments') === 0
                ? ['Summarize recent billing activity', 'Which orders need billing?', 'Show my recent payments']
                : path.indexOf('/orders/kitchen') === 0 || role === 'kitchen'
                  ? ['What should the kitchen prepare?', 'Which items are still preparing?']
                  : path.indexOf('/orders') === 0
                    ? ['Summarize open orders', 'Which orders need attention?', 'Explain this order queue']
                    : role === 'staff'
                      ? ['What orders are assigned to me?', 'What needs attention?']
                      : ['What can I ask about this page?', 'Summarize today’s activity'];

  function scrollToBottom() { messages.scrollTop = messages.scrollHeight; }

  function dismissGreeting() {
    window.clearTimeout(greetingTimer);
    if (greeting.hidden) return;
    greeting.hidden = true;
    try { window.localStorage.setItem(greetingStorageKey, 'true'); }
    catch (_) { /* Keep the assistant usable when browser storage is unavailable. */ }
  }

  function showGreetingOnce() {
    try {
      if (window.localStorage.getItem(greetingStorageKey) === 'true') return;
    } catch (_) { /* Show the greeting for this visit when browser storage is unavailable. */ }
    greeting.hidden = false;
    greetingTimer = window.setTimeout(dismissGreeting, 6500);
  }

  function saveHistory() {
    if (!authenticated || !historyKey) return;
    try { sessionStorage.setItem(historyKey, JSON.stringify(chatEntries.slice(-30))); }
    catch (_) { /* Keep chat usable when browser storage is unavailable. */ }
  }

  function renderMessage(entry, isTyping) {
    var bubble = document.createElement('div');
    bubble.className = 'bizflow-ai-message bizflow-ai-message--' + entry.kind;
    bubble.dataset.chatMessage = 'true';
    bubble.dataset.kind = entry.kind;
    if (entry.kind === 'assistant' && entry.text.indexOf(supportEmail) !== -1) {
      var textParts = entry.text.split(supportEmail);
      textParts.forEach(function (part, index) {
        if (part) bubble.appendChild(document.createTextNode(part));
        if (index < textParts.length - 1) {
          var supportLink = document.createElement('a');
          supportLink.className = 'bizflow-ai-support-email';
          supportLink.href = 'mailto:' + supportEmail;
          supportLink.textContent = supportEmail;
          bubble.appendChild(supportLink);
        }
      });
    } else {
      bubble.appendChild(document.createTextNode(entry.text));
    }
    if (isTyping) {
      var dots = document.createElement('span');
      dots.className = 'bizflow-ai-typing';
      dots.setAttribute('aria-label', 'AI is typing');
      dots.innerHTML = '<i></i><i></i><i></i>';
      bubble.appendChild(dots);
    }
    if (entry.sources && entry.sources.length) {
      var tags = document.createElement('div');
      tags.className = 'bizflow-ai-sources';
      entry.sources.forEach(function (source) {
        var tag = document.createElement('span');
        tag.className = 'bizflow-ai-source';
        tag.textContent = source;
        tags.appendChild(tag);
      });
      bubble.appendChild(tags);
    }
    messages.insertBefore(bubble, prompts);
    scrollToBottom();
    return bubble;
  }

  function addMessage(text, kind, sources, options) {
    var fullText = String(text || '');
    var entry = {text: fullText, kind: kind, sources: sources || []};
    var bubble = renderMessage(entry, options && options.typing);
    if (!(options && options.transient)) {
      chatEntries.push(entry);
      saveHistory();
      welcome.hidden = true;
      if (kind === 'assistant') {
        root.classList.add('is-speaking');
        window.clearTimeout(root._bizflowSpeechTimer);
        root._bizflowSpeechTimer = window.setTimeout(function () { root.classList.remove('is-speaking'); }, 1800);
      }
    }
    return bubble;
  }

  function restoreHistory() {
    if (!authenticated || !historyKey) return;
    try {
      var saved = JSON.parse(sessionStorage.getItem(historyKey) || '[]');
      if (!Array.isArray(saved)) return;
      chatEntries = saved.filter(function (entry) {
        return entry && typeof entry.text === 'string' && ['user', 'assistant', 'error'].indexOf(entry.kind) !== -1;
      }).slice(-30);
      if (chatEntries.length) {
        welcome.hidden = true;
        chatEntries.forEach(function (entry) { renderMessage(entry, false); });
      }
    } catch (_) { chatEntries = []; }
  }

  function setOpen(open) {
    window.clearTimeout(panelCloseTimer);
    if (open) {
      dismissGreeting();
      panel.hidden = false;
      panel.classList.remove('is-closing');
      panel.classList.add('is-open');
    } else if (!panel.hidden) {
      panel.classList.remove('is-open');
      panel.classList.add('is-closing');
      panelCloseTimer = window.setTimeout(function () {
        if (!panel.classList.contains('is-closing')) return;
        panel.hidden = true;
        panel.classList.remove('is-closing');
      }, 190);
    }
    panel.setAttribute('aria-hidden', String(!open));
    launcher.setAttribute('aria-expanded', String(open));
    if (open) input.focus();
    else launcher.focus();
  }

  examples.forEach(function (example) {
    var button = document.createElement('button');
    button.className = 'bizflow-ai-prompt';
    button.type = 'button';
    button.textContent = example;
    button.addEventListener('click', function () {
      input.value = example;
      input.focus();
    });
    prompts.appendChild(button);
  });

  launcher.addEventListener('click', function () { setOpen(!panel.classList.contains('is-open')); });
  greetingDismiss.addEventListener('click', dismissGreeting);
  closeButton.addEventListener('click', function () { setOpen(false); });
  clearButton.addEventListener('click', function () {
    if (!chatEntries.length) return;
    chatEntries = [];
    if (authenticated && historyKey) sessionStorage.removeItem(historyKey);
    messages.querySelectorAll('[data-chat-message="true"]').forEach(function (message) { message.remove(); });
    welcome.hidden = false;
    input.focus();
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !panel.hidden) setOpen(false);
  });
  input.addEventListener('input', function () {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 110) + 'px';
    input.style.overflowY = input.scrollHeight > 110 ? 'auto' : 'hidden';
  });
  input.addEventListener('keydown', function (event) {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    if (!sendButton.disabled) form.requestSubmit(sendButton);
  });

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    var question = input.value.trim();
    if (!question || sendButton.disabled) return;
    var recentHistory = chatEntries.filter(function (entry) { return entry.kind === 'user'; })
      .slice(-4).map(function (entry) { return entry.text.slice(0, 300); });
    addMessage(question, 'user');
    input.value = '';
    input.style.height = 'auto';
    input.style.overflowY = 'hidden';
    sendButton.disabled = true;
    root.classList.add('is-thinking');
    var loading = addMessage('Thinking', 'assistant', [], {typing: true, transient: true});
    try {
      var response = await fetch(authenticated ? '/api/ai/chat' : '/api/ai/public-chat', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(authenticated
          ? {question: question, page_context: page, history: recentHistory}
          : {question: question, history: recentHistory})
      });
      var body;
      try { body = await response.json(); }
      catch (_) { body = {}; }
      root.classList.remove('is-thinking');
      loading.remove();
      if (!response.ok) throw new Error(body.detail || 'Bizflow AI could not answer right now. Please try again.');
      addMessage(body.answer || 'No answer was returned.', 'assistant', body.sources || []);
    } catch (error) {
      root.classList.remove('is-thinking');
      loading.remove();
      addMessage(error.message || 'Connection failed. Please try again.', 'error');
    } finally {
      root.classList.remove('is-thinking');
      sendButton.disabled = false;
      input.focus();
    }
  });

  restoreHistory();
  showGreetingOnce();
}());
