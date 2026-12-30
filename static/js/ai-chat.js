(function () {
  'use strict';
  var root = document.getElementById('bizflow-ai');
  if (!root) return;
  var launcher = document.getElementById('bizflow-ai-launcher');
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
  var path = page.toLowerCase();

  var examples = path.indexOf('/login') === 0 || path.indexOf('/register') === 0
    ? ['What can Bizflow AI help with?', 'How does role-based access work?']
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
    bubble.appendChild(document.createTextNode(entry.text));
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
    var entry = {text: String(text || ''), kind: kind, sources: sources || []};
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
    panel.hidden = !open;
    panel.setAttribute('aria-hidden', String(!open));
    panel.classList.toggle('is-open', open);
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

  launcher.addEventListener('click', function () { setOpen(panel.hidden); });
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
    sendButton.disabled = true;
    if (!authenticated) {
      addMessage('Please sign in first. Bizflow AI uses your account role to answer questions from permitted business data.', 'assistant');
      sendButton.disabled = false;
      return;
    }
    var loading = addMessage('Looking at this page', 'assistant', [], {typing: true, transient: true});
    try {
      var response = await fetch('/api/ai/chat', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({question: question, page_context: page, history: recentHistory})
      });
      var body;
      try { body = await response.json(); }
      catch (_) { body = {}; }
      loading.remove();
      if (!response.ok) throw new Error(body.detail || 'Bizflow AI could not answer right now. Please try again.');
      addMessage(body.answer || 'No answer was returned.', 'assistant', body.sources || []);
    } catch (error) {
      loading.remove();
      addMessage(error.message || 'Connection failed. Please try again.', 'error');
    } finally {
      sendButton.disabled = false;
      input.focus();
    }
  });

  restoreHistory();
}());
