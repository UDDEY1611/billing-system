(function () {
  'use strict';
  var root = document.getElementById('bizflow-ai');
  if (!root) return;
  var launcher = document.getElementById('bizflow-ai-launcher');
  var panel = document.getElementById('bizflow-ai-panel');
  var closeButton = document.getElementById('bizflow-ai-close');
  var messages = document.getElementById('bizflow-ai-messages');
  var prompts = document.getElementById('bizflow-ai-prompts');
  var form = document.getElementById('bizflow-ai-form');
  var input = document.getElementById('bizflow-ai-question');
  var sendButton = document.getElementById('bizflow-ai-send');
  var role = String(root.dataset.role || 'staff').toLowerCase();

  var examples = {
    owner: ['How did sales do today?', 'What is low in stock?', 'Summarize open orders'],
    admin: ['How did sales do today?', 'What is low in stock?', 'Summarize open orders'],
    manager: ['How did sales do today?', 'What is low in stock?', 'Summarize open orders'],
    cashier: ['Which orders need billing?', 'Show my recent payments'],
    staff: ['What orders are assigned to me?', 'What needs attention?'],
    kitchen: ['What should the kitchen prepare?']
  };

  function scrollToBottom() { messages.scrollTop = messages.scrollHeight; }

  function addMessage(text, kind, sources) {
    var bubble = document.createElement('div');
    bubble.className = 'bizflow-ai-message bizflow-ai-message--' + kind;
    bubble.textContent = text;
    if (sources && sources.length) {
      var tags = document.createElement('div');
      tags.className = 'bizflow-ai-sources';
      sources.forEach(function (source) {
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

  function setOpen(open) {
    panel.hidden = !open;
    panel.setAttribute('aria-hidden', String(!open));
    launcher.setAttribute('aria-expanded', String(open));
    if (open) input.focus();
    else launcher.focus();
  }

  (examples[role] || examples.staff).forEach(function (example) {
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
    addMessage(question, 'user');
    input.value = '';
    input.style.height = 'auto';
    sendButton.disabled = true;
    var loading = addMessage('Checking permitted live data…', 'assistant');
    try {
      var response = await fetch('/api/ai/chat', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ question: question })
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
}());
