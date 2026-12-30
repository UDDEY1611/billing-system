/* ==========================================================================
   Role-Aware AI Chatbot Controller (Visitor, Staff/KDS/Cashier/Manager, Admin)
   Permissions are always resolved server-side via /api/chatbot/context.
   ========================================================================== */
(function () {
  'use strict';

  var root = document.getElementById('admin-chatbot-root');
  if (!root) return;

  var fab = document.getElementById('admin-chat-fab');
  var fabLabel = document.getElementById('admin-chat-fab-label');
  var panel = document.getElementById('admin-chat-panel');
  var titleEl = document.getElementById('admin-chat-title');
  var badgeEl = document.getElementById('admin-chat-badge');
  var subtitleEl = document.getElementById('admin-chat-subtitle');
  var closeBtn = document.getElementById('admin-chat-close');
  var clearBtn = document.getElementById('admin-chat-clear');
  var expandBtn = document.getElementById('admin-chat-expand');
  var suggestionsEl = document.getElementById('admin-chat-suggestions');
  var messagesEl = document.getElementById('admin-chat-messages');
  var form = document.getElementById('admin-chat-form');
  var input = document.getElementById('admin-chat-input');
  var sendBtn = document.getElementById('admin-chat-send');

  var currentContext = null;
  var historyLoaded = false;
  var chartInstances = [];
  var chartLibPromise = null;

  var CHART_COLORS = [
    '#ea580c', '#2563eb', '#059669', '#d97706', '#7c3aed', '#db2777', '#0891b2'
  ];

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatRichText(text) {
    var escaped = escapeHtml(text || '');
    // Safe relative links [label](/path)
    escaped = escaped.replace(/\[([^\]]+)\]\((\/[A-Za-z0-9\-_\/?=&]*)\)/g, '<a href="$2" style="color:#ea580c;font-weight:600;text-decoration:underline;">$1</a>');
    // Bold **...**
    escaped = escaped.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    // Inline code `...`
    escaped = escaped.replace(/`([^`]+)`/g, '<code>$1</code>');

    var lines = escaped.split('\n');
    var html = [];
    var inList = false;
    lines.forEach(function (line) {
      if (line.indexOf('- ') === 0) {
        if (!inList) {
          html.push('<ul>');
          inList = true;
        }
        html.push('<li>' + line.slice(2) + '</li>');
      } else {
        if (inList) {
          html.push('</ul>');
          inList = false;
        }
        if (line.trim() === '') {
          html.push('<div style="height:6px;"></div>');
        } else {
          html.push('<div>' + line + '</div>');
        }
      }
    });
    if (inList) html.push('</ul>');
    return html.join('');
  }

  function ensureChartJs() {
    if (window.Chart) return Promise.resolve(window.Chart);
    if (chartLibPromise) return chartLibPromise;
    chartLibPromise = new Promise(function (resolve) {
      var script = document.createElement('script');
      script.src = 'https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js';
      script.async = true;
      script.onload = function () { resolve(window.Chart || null); };
      script.onerror = function () { resolve(null); };
      document.head.appendChild(script);
    });
    return chartLibPromise;
  }

  function destroyCharts() {
    chartInstances.forEach(function (c) {
      try { c.destroy(); } catch (e) { /* ignore */ }
    });
    chartInstances = [];
  }

  function resetClientSession() {
    currentContext = null;
    historyLoaded = false;
    destroyCharts();
    if (messagesEl) messagesEl.innerHTML = '';
    if (suggestionsEl) suggestionsEl.innerHTML = '';
  }

  function renderTable(table) {
    if (!table || !Array.isArray(table.headers) || !Array.isArray(table.rows) || !table.rows.length) {
      return '';
    }
    var thead = '<thead><tr>' + table.headers.map(function (h) {
      return '<th>' + escapeHtml(h) + '</th>';
    }).join('') + '</tr></thead>';
    var tbody = '<tbody>' + table.rows.map(function (row) {
      return '<tr>' + row.map(function (cell) {
        return '<td>' + escapeHtml(cell) + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</tbody>';
    return '<div class="admin-chat-table-wrap"><table class="admin-chat-table">' + thead + tbody + '</table></div>';
  }

  function renderChartInto(container, chartSpec) {
    if (!chartSpec || !Array.isArray(chartSpec.labels) || !chartSpec.labels.length) return;
    var wrap = document.createElement('div');
    wrap.className = 'admin-chat-chart-wrap';
    if (chartSpec.title) {
      var cTitle = document.createElement('div');
      cTitle.className = 'admin-chat-chart-title';
      cTitle.textContent = chartSpec.title;
      wrap.appendChild(cTitle);
    }
    var box = document.createElement('div');
    box.className = 'admin-chat-chart-canvas-box';
    var canvas = document.createElement('canvas');
    box.appendChild(canvas);
    wrap.appendChild(box);
    container.appendChild(wrap);

    ensureChartJs().then(function (ChartLib) {
      if (!ChartLib) {
        box.innerHTML = '<div style="font-size:12px;color:#64748b;">Chart unavailable offline — see table above.</div>';
        return;
      }
      var isDoughnut = chartSpec.type === 'doughnut';
      var datasets = (chartSpec.datasets || []).map(function (ds, idx) {
        var color = CHART_COLORS[idx % CHART_COLORS.length];
        return {
          label: ds.label || 'Value',
          data: ds.data || [],
          backgroundColor: isDoughnut
            ? chartSpec.labels.map(function (_, i) { return CHART_COLORS[i % CHART_COLORS.length]; })
            : (chartSpec.type === 'line' ? 'rgba(234, 88, 12, 0.14)' : color),
          borderColor: isDoughnut ? '#ffffff' : color,
          borderWidth: 2,
          tension: 0.3,
          fill: chartSpec.type === 'line',
          borderRadius: chartSpec.type === 'bar' ? 6 : 0
        };
      });
      var instance = new ChartLib(canvas.getContext('2d'), {
        type: chartSpec.type || 'bar',
        data: { labels: chartSpec.labels, datasets: datasets },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              display: isDoughnut || datasets.length > 1,
              position: 'bottom',
              labels: { boxWidth: 10, font: { size: 10 } }
            }
          },
          scales: isDoughnut ? {} : {
            x: { ticks: { font: { size: 10 }, maxRotation: 35 } },
            y: { beginAtZero: true, ticks: { font: { size: 10 } } }
          }
        }
      });
      chartInstances.push(instance);
      scrollToBottom();
    });
  }

  function scrollToBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function appendWelcomeIfEmpty() {
    if (messagesEl.children.length > 0) return;
    var welcome = (currentContext && currentContext.welcome_message) ||
      'Welcome! How can I help you today?';
    var badge = (currentContext && currentContext.badge) || 'AI';
    appendMessage({
      role: 'assistant',
      content: welcome,
      period: badge + ' Ready'
    });
  }

  function appendMessage(msg) {
    var wrapper = document.createElement('div');
    wrapper.className = 'admin-chat-msg ' + (msg.role === 'user' ? 'is-user' : 'is-assistant');

    var bubble = document.createElement('div');
    bubble.className = 'admin-chat-bubble';

    if (msg.role !== 'user' && msg.period) {
      var pill = document.createElement('div');
      pill.className = 'admin-chat-period-pill';
      pill.textContent = msg.period;
      bubble.appendChild(pill);
    }

    var body = document.createElement('div');
    body.innerHTML = msg.role === 'user' ? escapeHtml(msg.content) : formatRichText(msg.content);
    bubble.appendChild(body);

    if (msg.role !== 'user' && msg.table) {
      var tableHolder = document.createElement('div');
      tableHolder.innerHTML = renderTable(msg.table);
      bubble.appendChild(tableHolder);
    }

    if (msg.role !== 'user' && msg.chart) {
      renderChartInto(bubble, msg.chart);
    }

    wrapper.appendChild(bubble);

    if (msg.created_at) {
      var meta = document.createElement('div');
      meta.className = 'admin-chat-meta';
      meta.textContent = msg.created_at;
      wrapper.appendChild(meta);
    }

    messagesEl.appendChild(wrapper);
    scrollToBottom();
  }

  function showTyping() {
    removeTyping();
    var el = document.createElement('div');
    el.id = 'admin-chat-typing-row';
    el.className = 'admin-chat-msg is-assistant';
    el.innerHTML = '<div class="admin-chat-typing" aria-label="Assistant is typing"><span></span><span></span><span></span></div>';
    messagesEl.appendChild(el);
    scrollToBottom();
  }

  function removeTyping() {
    var el = document.getElementById('admin-chat-typing-row');
    if (el) el.remove();
  }

  function renderSuggestions(list) {
    suggestionsEl.innerHTML = '';
    (list || []).forEach(function (item) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'admin-chat-chip';
      btn.textContent = item.label;
      btn.addEventListener('click', function () {
        sendQuestion(item.prompt);
      });
      suggestionsEl.appendChild(btn);
    });
  }

  async function syncContextAndHistory() {
    try {
      var res = await fetch('/api/chatbot/context', {
        credentials: 'same-origin',
        cache: 'no-store'
      });
      if (!res.ok) {
        appendWelcomeIfEmpty();
        return;
      }
      var ctx = await res.json();
      currentContext = ctx;

      if (titleEl) titleEl.textContent = ctx.title || 'UH Billing Assistant';
      if (subtitleEl) subtitleEl.textContent = ctx.subtitle || '';
      if (badgeEl) badgeEl.textContent = ctx.badge || 'HELP';
      if (fabLabel) fabLabel.textContent = ctx.is_admin ? 'Admin AI' : 'AI Help';
      if (input) {
        input.placeholder = ctx.is_admin
          ? 'Ask about sales, revenue, stock, invoices…'
          : (ctx.authenticated ? 'Ask about POS, Kitchen Display, or tables…' : 'Ask about UH Billing features or login…');
      }

      renderSuggestions(ctx.suggestions || []);

      if (ctx.is_admin && ctx.has_history && !historyLoaded) {
        historyLoaded = true;
        var hRes = await fetch('/api/admin-assistant/history', {
          credentials: 'same-origin',
          cache: 'no-store'
        });
        if (hRes.ok) {
          var hData = await hRes.json();
          var msgs = hData.messages || [];
          messagesEl.innerHTML = '';
          destroyCharts();
          if (!msgs.length) {
            appendWelcomeIfEmpty();
          } else {
            msgs.forEach(appendMessage);
          }
          return;
        }
      }
      appendWelcomeIfEmpty();
    } catch (e) {
      appendWelcomeIfEmpty();
    }
  }

  async function sendQuestion(text) {
    var q = (text || '').trim();
    if (!q) return;

    appendMessage({ role: 'user', content: q });
    input.value = '';
    input.disabled = true;
    sendBtn.disabled = true;
    showTyping();

    try {
      var res = await fetch('/api/chatbot/chat', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: q })
      });
      removeTyping();

      if (!res.ok) {
        var errData = await res.json().catch(function () { return {}; });
        appendMessage({
          role: 'assistant',
          content: errData.detail || 'Sorry, I could not process that request right now.',
          period: 'Error'
        });
        return;
      }
      var reply = await res.json();
      appendMessage(reply);
    } catch (err) {
      removeTyping();
      appendMessage({
        role: 'assistant',
        content: 'Network error while contacting the assistant.',
        period: 'Error'
      });
    } finally {
      input.disabled = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  function openPanel() {
    panel.classList.add('is-open');
    panel.setAttribute('aria-hidden', 'false');
    fab.classList.add('is-hidden');
    fab.setAttribute('aria-expanded', 'true');
    syncContextAndHistory();
    setTimeout(function () { input.focus(); }, 120);
  }

  function closePanel() {
    panel.classList.remove('is-open');
    panel.setAttribute('aria-hidden', 'true');
    fab.classList.remove('is-hidden');
    fab.setAttribute('aria-expanded', 'false');
  }

  fab.addEventListener('click', openPanel);
  closeBtn.addEventListener('click', closePanel);

  if (expandBtn) {
    expandBtn.addEventListener('click', function () {
      panel.classList.toggle('is-expanded');
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener('click', async function () {
      if (currentContext && currentContext.is_admin) {
        try {
          await fetch('/api/admin-assistant/history', {
            method: 'DELETE',
            credentials: 'same-origin'
          });
        } catch (e) { /* ignore */ }
      }
      destroyCharts();
      messagesEl.innerHTML = '';
      appendWelcomeIfEmpty();
      if (window.showToast) window.showToast('Chat cleared', 'info');
    });
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    sendQuestion(input.value);
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && panel.classList.contains('is-open')) {
      closePanel();
    }
  });

  // Immediately clear private session state on logout links or /logout page
  if (window.location.pathname === '/logout') {
    resetClientSession();
  }
  document.querySelectorAll('a[href="/logout"], #btn-logout').forEach(function (el) {
    el.addEventListener('click', resetClientSession);
  });

  // Sync launcher label on load from server context
  fetch('/api/chatbot/context', { credentials: 'same-origin', cache: 'no-store' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (ctx) {
      if (ctx && fabLabel) {
        currentContext = ctx;
        fabLabel.textContent = ctx.is_admin ? 'Admin AI' : 'AI Help';
      }
    })
    .catch(function () { /* ignore */ });
})();
