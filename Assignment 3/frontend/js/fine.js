window.addEventListener('load', () => {
  requireAuth();
  renderNav('fine');
  renderStudentBadge();
  renderFines();
});

async function renderFines() {
  const tableBody    = document.getElementById('fineTableBody');
  const totalDisplay = document.getElementById('totalOutstanding');
  try {
    const data  = await api('/api/my/fines');
    const fines = data.fines || [];
    let outstanding = 0;

    if (fines.length === 0) {
      tableBody.innerHTML       = '<tr><td colspan="5" class="muted" style="text-align:center;padding:2rem">No fines on your account. 🎉</td></tr>';
      totalDisplay.textContent  = 'Rs. 0.00';
      totalDisplay.style.color  = 'var(--primary)';
      return;
    }

    tableBody.innerHTML = fines.map(row => {
      const amount = parseFloat(row.amount || 0);
      if (row.status === 'unpaid') outstanding += amount;
      const payBtn = row.status === 'unpaid'
        ? `<button type="button" class="pay-fine-btn btn-primary"
              data-fine-id="${row.fine_id}"
              style="padding:.3rem .7rem;font-size:.8rem">
              Pay Now
            </button>`
        : `<span class="muted" style="font-size:.8rem">Paid ${row.paid_at ? new Date(row.paid_at).toLocaleDateString() : ''}</span>`;
      return `
        <tr>
          <td><code>#${row.fine_id}</code></td>
          <td style="font-weight:500">${row.title}</td>
          <td>${new Date(row.created_at).toLocaleDateString()}</td>
          <td style="font-weight:600;color:${amount > 0 ? 'var(--danger)' : 'inherit'}">Rs. ${amount.toFixed(2)}</td>
          <td>
            <span class="badge ${row.status}" style="margin-right:.4rem">${row.status}</span>
            ${payBtn}
          </td>
        </tr>`;
    }).join('');

    totalDisplay.textContent = `Rs. ${outstanding.toFixed(2)}`;
    totalDisplay.style.color = outstanding > 0 ? 'var(--danger)' : 'var(--primary)';

    tableBody.querySelectorAll('.pay-fine-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('Simulate payment for this fine?')) return;
        btn.disabled    = true;
        btn.textContent = 'Processing…';
        try {
          await api('/api/fines/pay', 'POST', { fine_id: parseInt(btn.dataset.fineId, 10) });
          await renderFines();
        } catch (e) {
          alert(e.message);
          btn.disabled    = false;
          btn.textContent = 'Pay Now';
        }
      });
    });
  } catch (err) {
    tableBody.innerHTML = `<tr><td colspan="5" style="color:var(--danger);text-align:center;padding:1.5rem">Error: ${err.message}</td></tr>`;
  }
}
