window.addEventListener('load', () => {
  requireAuth();
  renderNav('transaction');
  renderStudentBadge();
  loadHistory();
});

async function loadHistory() {
  const tbody = document.getElementById('historyLogTableBody');
  try {
    const data = await api('/api/my/history');
    if (!data.history || data.history.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="muted" style="text-align:center;padding:2rem">No transaction history found.</td></tr>';
      return;
    }
    tbody.innerHTML = data.history.map(entry => {
      const statusClass = entry.status === 'returned' ? 'status-returned' : 'status-issued';
      return `
        <tr>
          <td><code>${entry.transaction_id}</code></td>
          <td style="font-weight:500">${entry.title}</td>
          <td>${entry.author}</td>
          <td>${new Date(entry.issue_date).toLocaleDateString()}</td>
          <td>${new Date(entry.due_date).toLocaleDateString()}</td>
          <td>${entry.return_date ? new Date(entry.return_date).toLocaleDateString() : '—'}</td>
          <td><span class="badge ${entry.status}">${entry.status}</span></td>
        </tr>`;
    }).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" style="color:var(--danger);text-align:center;padding:1.5rem">Error: ${err.message}</td></tr>`;
  }
}
