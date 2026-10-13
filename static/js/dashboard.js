/**
 * UH Billing System — Dashboard Controller
 */

async function refreshDashboardStats() {
  try {
    const res = await fetch('/api/dashboard/stats');
    if (!res.ok) return;
    const stats = await res.json();

    const revEl = document.getElementById('stat-revenue');
    const ordEl = document.getElementById('stat-orders');
    const bllEl = document.getElementById('stat-bills');
    const itmEl = document.getElementById('stat-items');
    const cstEl = document.getElementById('stat-customers');

    if (revEl) revEl.textContent = '₹' + stats.total_revenue.toFixed(2);
    if (ordEl) ordEl.textContent = stats.total_orders;
    if (bllEl) bllEl.textContent = stats.total_bills;
    if (itmEl) itmEl.textContent = stats.total_items;
    if (cstEl) cstEl.textContent = stats.total_customers;
  } catch (err) {
    console.error('Failed to refresh dashboard stats', err);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  // Auto-refresh stats every 30 seconds
  setInterval(refreshDashboardStats, 30000);
});
