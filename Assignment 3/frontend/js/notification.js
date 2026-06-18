window.addEventListener('load', () => {
  requireAuth();
  renderNav('notification');
  renderStudentBadge();
  loadNotifications();
});

async function loadNotifications() {
  const container = document.getElementById('notificationListContainer');
  try {
    const res   = await api('/api/my/notifications');
    const items = res.notifications || [];

    if (items.length === 0) {
      container.innerHTML = '<p class="muted" style="text-align:center;padding:2rem">No notifications yet.</p>';
      return;
    }

    container.innerHTML = items.map(n => {
      const unread = !n.is_read;
      return `
        <div class="alert-item ${n.type === 'critical' ? 'critical' : ''}"
             style="${unread ? '' : 'opacity:.75'}">
          <h4>${n.title}${unread ? ' <span style="color:var(--primary);font-size:.8rem">● New</span>' : ''}</h4>
          <p>${n.message}</p>
          <p style="font-size:.78rem;margin-top:.4rem;opacity:.65">${new Date(n.created_at).toLocaleString()}</p>
        </div>`;
    }).join('');

    if (items.some(n => !n.is_read)) {
      await api('/api/my/notifications/read', 'POST');
    }
  } catch (err) {
    container.innerHTML = `<p style="color:var(--danger);text-align:center;padding:1rem">Error: ${err.message}</p>`;
  }
}
