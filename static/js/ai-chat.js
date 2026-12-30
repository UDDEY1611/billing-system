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

  function publicGuideAnswer(question) {
    var q = String(question || '').toLowerCase();
    if (/\b(role|permission|access|admin|manager|staff|cashier|kitchen)\b/.test(q)) {
      return 'Bizflow changes what you can see and do based on your signed-in role. Admins and owners manage the business; managers handle permitted day-to-day operations; staff and kitchen users see the workflows assigned to them. Business answers are checked on the server against your account permissions.';
    }
    if (/\b(register|sign up|create.*account|new account|setup|onboard)\b/.test(q)) {
      return 'Choose “Create an account” to register a restaurant owner account. Enter the restaurant details and create your login, then complete the setup steps to add your menu and start using Bizflow. Team members can be added and assigned roles after setup.';
    }
    if (/\b(login|log in|sign in|password|username)\b/.test(q)) {
      return 'On the login page, sign in with your email address or username and password. After sign-in, Bizflow opens the workspace available to your role. If you are new, use “Create an account” to register a restaurant.';
    }
    if (/\b(order|kitchen|table|takeaway|delivery)\b/.test(q)) {
      return 'Orders can be created and followed through Bizflow’s order and kitchen workflows. Staff see the tasks their role permits, while managers and owners can access broader operational views. The Kitchen Display keeps preparation work visible to kitchen users.';
    }
    if (/\b(bill|billing|payment|pos|sale|checkout|receipt)\b/.test(q)) {
      return 'Bizflow POS brings checkout, billing and payment records into one workflow. Staff can use the POS actions allowed for their role, and permitted managers or owners can review wider sales and billing activity.';
    }
    if (/\b(inventory|stock|product|menu|item)\b/.test(q)) {
      return 'Bizflow keeps menu and inventory tools alongside orders and billing. You can review products and stock according to your role; authorized managers and owners can handle broader inventory work.';
    }
    if (/\b(report|revenue|performance|customer|staff|useful|benefit|help|work|what can|how does|how do i use)\b/.test(q)) {
      return 'Bizflow brings restaurant POS billing, orders, kitchen workflows, inventory, customers, staff tools and reports into one workspace. It helps reduce manual handoffs and makes day-to-day activity easier to follow. Sign in to get answers using the data and pages your role is permitted to access.';
    }
    return 'I can explain how Bizflow works, the login and restaurant registration steps, role-based access, and the POS, orders, kitchen, inventory and reporting features. For live business details, sign in so I can use the information your role is permitted to access.';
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
      addMessage(publicGuideAnswer(question), 'assistant');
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
