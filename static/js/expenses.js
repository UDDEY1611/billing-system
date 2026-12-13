(function () {
  'use strict';
  var form = document.getElementById('expense-form');
  var rows = document.getElementById('expense-rows');
  var expenses = [];

  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }
  function localDate(value) {
    var date = value ? new Date(value) : new Date();
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }
  async function api(url, options) {
    var response = await fetch(url, Object.assign({ credentials: 'same-origin', headers: { Accept: 'application/json' } }, options || {}));
    var result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Request failed (' + response.status + ')');
    return result;
  }
  function message(text, isError) {
    var node = document.getElementById('expense-message');
    node.textContent = text;
    node.style.color = isError ? '#c94b4b' : '';
  }
  async function load() {
    try {
      expenses = await api('/inventory/api/expenses?include_voided=true');
      rows.innerHTML = expenses.map(function (expense) {
        return '<tr><td>' + escapeHtml(localDate(expense.expense_date)) + '</td><td>' +
          escapeHtml(expense.category) + '</td><td>' + escapeHtml(expense.description || '—') +
          '</td><td>₹' + escapeHtml(expense.amount) + '</td><td>' + escapeHtml(expense.payment_method) +
          '</td><td>' + escapeHtml(expense.status) + '</td><td>' +
          (expense.status === 'posted' ? '<button class="btn btn-secondary btn-sm" data-edit="' + expense.id +
          '">Edit</button> <button class="btn btn-danger btn-sm" data-void="' + expense.id + '">Void</button>' : '—') +
          '</td></tr>';
      }).join('') || '<tr><td colspan="7">No expenses recorded.</td></tr>';
    } catch (error) {
      message(error.message, true);
    }
  }
  function clearForm() {
    form.reset();
    document.getElementById('expense-id').value = '';
    document.getElementById('expense-date').value = localDate();
    form.querySelector('[type="submit"]').textContent = 'Save expense';
    document.getElementById('expense-cancel-edit').hidden = true;
  }
  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    var id = document.getElementById('expense-id').value;
    var date = document.getElementById('expense-date').value;
    var payload = {
      category: document.getElementById('expense-category').value,
      description: document.getElementById('expense-description').value || null,
      amount: document.getElementById('expense-amount').value,
      payment_method: document.getElementById('expense-method').value,
      expense_date: new Date(date + 'T12:00:00').toISOString()
    };
    try {
      await api(id ? '/inventory/api/expenses/' + encodeURIComponent(id) : '/inventory/api/expenses', {
        method: id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(payload)
      });
      clearForm();
      message(id ? 'Expense updated.' : 'Expense saved.');
      await load();
    } catch (error) {
      message(error.message, true);
    }
  });
  rows.addEventListener('click', async function (event) {
    var edit = event.target.closest('[data-edit]');
    var voidButton = event.target.closest('[data-void]');
    if (edit) {
      var expense = expenses.find(function (record) { return String(record.id) === edit.dataset.edit; });
      if (!expense) return;
      document.getElementById('expense-id').value = expense.id;
      document.getElementById('expense-category').value = expense.category;
      document.getElementById('expense-description').value = expense.description || '';
      document.getElementById('expense-amount').value = expense.amount;
      document.getElementById('expense-method').value = expense.payment_method;
      document.getElementById('expense-date').value = localDate(expense.expense_date);
      form.querySelector('[type="submit"]').textContent = 'Update expense';
      document.getElementById('expense-cancel-edit').hidden = false;
      return;
    }
    if (voidButton) {
      var reason = window.prompt('Reason for voiding this expense:');
      if (reason === null) return;
      try {
        await api('/inventory/api/expenses/' + encodeURIComponent(voidButton.dataset.void) +
          '?reason=' + encodeURIComponent(reason), { method: 'DELETE' });
        message('Expense voided; the record was retained.');
        await load();
      } catch (error) {
        message(error.message, true);
      }
    }
  });
  document.getElementById('expense-cancel-edit').addEventListener('click', clearForm);
  clearForm();
  load();
}());
