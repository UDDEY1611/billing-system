/**
 * UH Billing System — Payments Controller
 */

function openRefundModal(paymentId, maxAmount) {
  document.getElementById('refund-payment-id').value = paymentId;
  document.getElementById('refund-max-text').textContent = `Max refundable: ₹${parseFloat(maxAmount).toFixed(2)}`;
  document.getElementById('refund-amount').value = maxAmount;
  document.getElementById('refund-amount').max = maxAmount;
  document.getElementById('refund-reason').value = '';
  openModal('refund-modal');
}

async function processRefund(e) {
  e.preventDefault();
  const paymentId = document.getElementById('refund-payment-id').value;
  const payload = {
    amount: parseFloat(document.getElementById('refund-amount').value) || 0,
    reason: document.getElementById('refund-reason').value.trim() || 'Customer requested refund',
  };

  try {
    const res = await fetch(`/payments/api/${paymentId}/refund`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Refund failed');
    }

    showToast('Refund processed successfully!', 'success');
    closeModal('refund-modal');
    setTimeout(() => window.location.reload(), 800);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function searchPayments() {
  const q = (document.getElementById('payment-search-input')?.value || '')
              .trim().toLowerCase();
  const rows = document.querySelectorAll('.data-table tbody tr');

  rows.forEach((row) => {
    // skip empty-state rows (colspan td)
    if (row.querySelector('td[colspan]')) { row.style.display = ''; return; }
    if (!q) { row.style.display = ''; return; }

    // match across order id, method, amount, status, date
    const text = (row.textContent || '').toLowerCase();
    row.style.display = text.includes(q) ? '' : 'none';
  });
}

let paymentToDelete = null;

function promptDeletePayment(paymentId) {
  paymentToDelete = paymentId;
  const modal = document.getElementById('delete-payment-modal');
  if (modal) modal.style.display = 'flex';
}

function closeDeletePaymentModal() {
  paymentToDelete = null;
  const modal = document.getElementById('delete-payment-modal');
  if (modal) modal.style.display = 'none';
}

async function confirmDeletePayment() {
  if (!paymentToDelete) return;
  try {
    const res = await fetch(`/payments/api/${paymentToDelete}`, { method: 'DELETE' });
    const data = await res.json();
    if (data.success) {
      showToast(data.message, 'success');
      setTimeout(() => window.location.reload(), 500);
    } else {
      showToast(data.message || 'Failed to delete payment', 'error');
    }
  } catch(e) {
    showToast(e.message, 'error');
  } finally {
    closeDeletePaymentModal();
  }
}
