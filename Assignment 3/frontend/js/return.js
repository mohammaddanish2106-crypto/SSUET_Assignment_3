window.addEventListener('load', () => {
  requireAuth();
  renderNav('return');
  renderStudentBadge();
});

document.getElementById('returnForm').addEventListener('submit', async e => {
  e.preventDefault();
  const txnId    = document.getElementById('txnInput').value.trim();
  const feedback = document.getElementById('feedbackMessage');
  feedback.style.display = 'none';

  try {
    const data = await api('/api/return', 'POST', { transaction_id: txnId });
    feedback.style.display = 'block';
    if (data.fine_generated > 0) {
      feedback.style.borderColor = '#f87171';
      feedback.style.background  = '#fff5f5';
      feedback.innerHTML = `<strong style="color:#b91c1c">Return Processed — Overdue</strong><br>
        Book returned, but a fine of <strong>Rs. ${data.fine_generated.toFixed(2)}</strong> has been applied to your account.`;
    } else {
      feedback.style.borderColor = '#6ee7b7';
      feedback.style.background  = '#f0fdf4';
      feedback.innerHTML = `<strong style="color:#065f46">✅ Success!</strong> Book returned on time. Thank you!`;
    }
    document.getElementById('txnInput').value = '';
  } catch (err) {
    feedback.style.display     = 'block';
    feedback.style.borderColor = '#f87171';
    feedback.style.background  = '#fff5f5';
    feedback.innerHTML = `<strong style="color:#b91c1c">Error:</strong> ${err.message}`;
  }
});
