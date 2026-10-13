/**
 * UH Billing System — Bills & Receipts Controller
 */

function searchBills() {
  const query = (document.getElementById('bill-search-input')?.value || '').toLowerCase().trim();
  const rows = document.querySelectorAll('#bills-table-body tr');

  rows.forEach((row) => {
    const text = row.textContent.toLowerCase();
    if (!query || text.includes(query)) {
      row.style.display = '';
    } else {
      row.style.display = 'none';
    }
  });
}

function viewReceipt(billId) {
  window.open(`/bills/receipt-html/${billId}`, '_blank', 'width=380,height=600');
}
