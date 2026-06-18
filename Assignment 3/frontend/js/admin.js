/**
 * SSUET Admin Dashboard — admin.js
 * Tabs: Overview | Analytics | Students | Books | Admins | Logs
 */

// ── Boot ──────────────────────────────────────────────────────────────────────
window.addEventListener('load', () => {
  const stu = JSON.parse(localStorage.getItem('student') || 'null');
  if (!stu || stu.role !== 'admin') { location.replace('/login'); return; }

  const badge = document.getElementById('adminNameBadge');
  if (badge) badge.textContent = stu.name || stu.id || 'Admin';

  document.getElementById('topbarLogout')
    ?.addEventListener('click', handleLogout);

  initTabs();
  loadMetrics();
  loadActivities();
});

// ── Tab switching ─────────────────────────────────────────────────────────────
function initTabs() {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
      const panel = document.getElementById('tab-' + btn.dataset.tab);
      if (panel) panel.classList.add('active');

      const tab = btn.dataset.tab;
      if (tab === 'analytics') loadAnalytics();
      if (tab === 'students')  loadStudents();
      if (tab === 'books')     initBooksTab();
      if (tab === 'admins')    loadAdmins();
      if (tab === 'logs')      loadLogs(1);
    });
  });
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: OVERVIEW
// ═══════════════════════════════════════════════════════════════════════════════
async function loadMetrics() {
  try {
    const d = await api('/api/admin/metrics');
    const s = d.summary || {};

    setText('m-total-issued',    s.total_issued      ?? 0);
    setText('m-overdue-count',   s.overdue_books      ?? 0);
    setText('m-active-users',    s.active_borrowers   ?? 0);
    setText('m-fines-pool',      'Rs. ' + fmt(s.fine_summary?.outstanding));
    setText('m-active-students', s.active_students    ?? 0);
    setText('m-logs-today',      s.logs_today         ?? 0);

    const inv = s.active_inventory || {};
    setText('inv-total-count',    inv.total     ?? 0);
    setText('inv-shelf-count',    inv.available ?? 0);
    setText('inv-borrowed-count', inv.borrowed  ?? 0);

    setText('fine-outstanding-val', 'Rs. ' + fmt(s.fine_summary?.outstanding));
    setText('fine-collected-val',   'Rs. ' + fmt(s.fine_summary?.collected));

    // Mirror to Books tab
    setText('books-tab-total',     inv.total     ?? 0);
    setText('books-tab-available', inv.available ?? 0);
    setText('books-tab-issued',    inv.borrowed  ?? 0);

    // Defaulters table
    const defBody = document.getElementById('defaulterTableBody');
    const defs = d.defaulters || [];
    defBody.innerHTML = defs.length === 0
      ? '<tr><td colspan="4" class="tc muted">No overdue loans 🎉</td></tr>'
      : defs.map(r => `<tr>
          <td><code>${esc(r.student_id)}</code></td>
          <td>${esc(r.full_name)}</td>
          <td>${esc(r.title)}</td>
          <td><span class="overdue-pill">${r.days_overdue} day(s)</span></td>
        </tr>`).join('');

    // Daily transactions bar chart
    const txns  = d.daily_transactions || [];
    const maxTx = Math.max(...txns.map(r => r.tx_count), 1);
    document.getElementById('dailyTxContainer').innerHTML = txns.length === 0
      ? '<p class="muted">No transactions yet.</p>'
      : txns.map(r => `
          <div class="bar-item">
            <span class="bar-lbl">${esc(r.tx_date)}</span>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.round(r.tx_count / maxTx * 100)}%"></div></div>
            <span class="bar-val">${r.tx_count}</span>
          </div>`).join('');

    // Most borrowed books
    document.getElementById('popularTitlesContainer').innerHTML =
      (d.most_borrowed || []).length === 0
        ? '<p class="muted">No borrow data yet.</p>'
        : d.most_borrowed.map((b, i) => `
            <div class="rank-item">
              <span class="rank-num ${i < 3 ? 'top' : ''}">${i + 1}</span>
              <span class="rank-title">${esc(b.title)}</span>
              <span class="rank-count">${b.count}× borrowed</span>
            </div>`).join('');

    // Branch stats
    document.getElementById('branchStatsContainer').innerHTML =
      (d.branch_stats || []).length === 0
        ? '<p class="muted">No branch data.</p>'
        : d.branch_stats.map(b => `
            <div class="summary-row">
              <span>${esc(b.name)}</span>
              <strong>${b.total_issued} issued</strong>
            </div>`).join('');

  } catch (err) {
    console.error('Metrics load failed:', err);
    document.getElementById('dailyTxContainer').innerHTML =
      `<p style="color:var(--danger)">Error loading metrics: ${esc(err.message)}</p>`;
  }
}

async function loadActivities() {
  try {
    const d = await api('/api/admin/activities');
    const body = document.getElementById('activityBody');
    const acts = d.activities || [];
    body.innerHTML = acts.length === 0
      ? '<tr><td colspan="3" class="tc muted">No recent activity.</td></tr>'
      : acts.map(a => `<tr>
          <td>${esc(a.full_name)}</td>
          <td>${esc(a.title)}</td>
          <td><span class="badge ${esc(a.status)}">${esc(a.status)}</span></td>
        </tr>`).join('');
  } catch (e) {
    console.error('Activities load failed:', e);
    document.getElementById('activityBody').innerHTML =
      `<tr><td colspan="3" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: ANALYTICS
// ═══════════════════════════════════════════════════════════════════════════════
async function loadAnalytics() {
  try {
    const d = await api('/api/admin/metrics');

    // Department stats
    const deptBody = document.getElementById('deptStatsBody');
    deptBody.innerHTML = (d.dept_stats || []).length === 0
      ? '<tr><td colspan="4" class="tc muted">No data.</td></tr>'
      : d.dept_stats.map(r => `<tr>
          <td><strong>${esc(r.department)}</strong></td>
          <td>${r.active_borrowers}</td>
          <td>${r.total_borrows}</td>
          <td>Rs. ${fmt(r.total_fines)}</td>
        </tr>`).join('');

    // Fine trends
    const ftBody = document.getElementById('fineTrendsBody');
    ftBody.innerHTML = (d.fine_trends || []).length === 0
      ? '<tr><td colspan="4" class="tc muted">No data.</td></tr>'
      : d.fine_trends.map(r => `<tr>
          <td>${esc(r.month)}</td>
          <td>${r.fines_issued}</td>
          <td>Rs. ${fmt(r.total_amount)}</td>
          <td style="color:var(--primary)">Rs. ${fmt(r.collected)}</td>
        </tr>`).join('');

    // Peak hours bar chart
    const hours = d.peak_hours || [];
    const maxH  = Math.max(...hours.map(h => h.issue_count), 1);
    document.getElementById('peakHoursContainer').innerHTML = hours.length === 0
      ? '<p class="muted">No data.</p>'
      : hours.slice(0, 12).map(h => `
          <div class="bar-item">
            <span class="bar-lbl">${String(h.hour_of_day).padStart(2, '0')}:00</span>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.round(h.issue_count / maxH * 100)}%"></div></div>
            <span class="bar-val">${h.issue_count}</span>
          </div>`).join('');

    // Most active students
    document.getElementById('activeStudentsContainer').innerHTML =
      (d.most_active_students || []).length === 0
        ? '<p class="muted">No data.</p>'
        : d.most_active_students.map((s, i) => `
            <div class="summary-row">
              <span>${i + 1}. <strong>${esc(s.full_name)}</strong>
                <small class="muted"> (${esc(s.department)})</small></span>
              <span class="muted">${s.total_borrows} books</span>
            </div>`).join('');

  } catch (e) {
    console.error('Analytics load failed:', e);
    document.getElementById('deptStatsBody').innerHTML =
      `<tr><td colspan="4" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: STUDENTS
// ═══════════════════════════════════════════════════════════════════════════════
let allStudents = [];

async function loadStudents() {
  const body = document.getElementById('studentsTableBody');
  body.innerHTML = '<tr><td colspan="9" class="tc muted">Loading…</td></tr>';
  try {
    const d = await api('/api/admin/students');
    allStudents = d.students || [];
    renderStudentsTable(allStudents);

    // Re-wire search (clone removes old listeners)
    const old = document.getElementById('studentSearch');
    const inp = old.cloneNode(true);
    old.parentNode.replaceChild(inp, old);
    inp.addEventListener('input', e => {
      const q = e.target.value.toLowerCase().trim();
      renderStudentsTable(
        q ? allStudents.filter(s =>
          s.student_id.toLowerCase().includes(q) ||
          s.full_name.toLowerCase().includes(q) ||
          (s.email || '').toLowerCase().includes(q)
        ) : allStudents
      );
    });
  } catch (e) {
    body.innerHTML =
      `<tr><td colspan="9" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

function renderStudentsTable(rows) {
  const body = document.getElementById('studentsTableBody');
  if (rows.length === 0) {
    body.innerHTML = '<tr><td colspan="9" class="tc muted">No students found.</td></tr>';
    return;
  }
  body.innerHTML = rows.map(s => `
    <tr>
      <td><code>${esc(s.student_id)}</code></td>
      <td>${esc(s.full_name)}</td>
      <td style="font-size:.8rem">${esc(s.email || '—')}</td>
      <td>${esc(s.department)}</td>
      <td>${s.semester}</td>
      <td><span class="badge ${esc(s.role_name)}">${esc(s.role_name)}</span></td>
      <td><span class="badge ${esc(s.status)}">${esc(s.status)}</span></td>
      <td>${s.total_borrows}</td>
      <td style="white-space:nowrap">
        <select id="sel-${esc(s.student_id)}"
          style="padding:.25rem .4rem;border-radius:6px;border:1.5px solid var(--border-strong);
                 font-size:.8rem;font-family:inherit;background:#fafcfb">
          ${['active', 'inactive', 'suspended', 'graduated'].map(st =>
            `<option value="${st}" ${s.status === st ? 'selected' : ''}>${st}</option>`
          ).join('')}
        </select>
        <button class="btn-ghost"
          style="padding:.25rem .65rem;font-size:.78rem;margin-left:.3rem"
          onclick="updateStudentStatus('${esc(s.student_id)}')">Apply</button>
      </td>
    </tr>`).join('');
}

async function updateStudentStatus(studentId) {
  const sel = document.getElementById('sel-' + studentId);
  if (!sel) return;
  try {
    await api(`/api/admin/students/${encodeURIComponent(studentId)}`, 'PATCH', { status: sel.value });
    await loadStudents();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: BOOKS
// ═══════════════════════════════════════════════════════════════════════════════
let booksTabInit = false;

function initBooksTab() {
  if (booksTabInit) { loadAdminBooks(); return; }
  booksTabInit = true;

  document.getElementById('addBookForm').addEventListener('submit', async e => {
    e.preventDefault();
    const msg = document.getElementById('bookAddMsg');
    msg.style.color = 'var(--muted)';
    msg.textContent = 'Adding…';
    try {
      await api('/api/admin/books', 'POST', {
        isbn:           document.getElementById('b-isbn').value.trim(),
        title:          document.getElementById('b-title').value.trim(),
        author:         document.getElementById('b-author').value.trim(),
        category:       document.getElementById('b-category').value.trim(),
        qr_code:        document.getElementById('b-qr').value.trim(),
        shelf_location: document.getElementById('b-shelf').value.trim(),
        branch_id:      parseInt(document.getElementById('b-branch').value, 10),
      });
      document.getElementById('addBookForm').reset();
      msg.style.color = 'var(--primary)';
      msg.textContent = '✅ Book added successfully!';
      loadMetrics();
      loadAdminBooks();
    } catch (err) {
      msg.style.color = 'var(--danger)';
      msg.textContent = '❌ ' + err.message;
    }
  });

  document.getElementById('bookSearchAdminBtn')?.addEventListener('click', loadAdminBooks);
  document.getElementById('bookSearchAdmin')?.addEventListener('keydown', e => {
    if (e.key === 'Enter') loadAdminBooks();
  });

  loadAdminBooks();
}

async function loadAdminBooks() {
  const body   = document.getElementById('adminBooksBody');
  const search = document.getElementById('bookSearchAdmin')?.value.trim() || '';
  body.innerHTML = '<tr><td colspan="8" class="tc muted">Loading…</td></tr>';
  try {
    const url = '/api/books' + (search ? `?search=${encodeURIComponent(search)}` : '');
    const d   = await api(url);
    const books = d.books || [];
    if (books.length === 0) {
      body.innerHTML = '<tr><td colspan="8" class="tc muted">No books found.</td></tr>';
      return;
    }
    body.innerHTML = books.map(b => `
      <tr>
        <td>${b.book_id}</td>
        <td><strong>${esc(b.title)}</strong></td>
        <td>${esc(b.author)}</td>
        <td>${esc(b.category)}</td>
        <td>${esc(b.branch_name || '—')}</td>
        <td><code>${esc(b.shelf_location || '—')}</code></td>
        <td><span class="badge ${b.is_available ? 'returned' : 'issued'}">${b.is_available ? 'Available' : 'Issued'}</span></td>
        <td>
          <button class="btn-ghost"
            style="padding:.25rem .6rem;font-size:.78rem;color:var(--danger);border-color:rgba(225,29,72,.4)"
            onclick="deleteBook(${b.book_id}, '${esc(b.title).replace(/'/g, "&#39;")}')"
            ${!b.is_available ? 'disabled title="Currently issued — cannot delete"' : ''}>
            🗑 Delete
          </button>
        </td>
      </tr>`).join('');
  } catch (e) {
    body.innerHTML =
      `<tr><td colspan="8" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

async function deleteBook(bookId, title) {
  if (!confirm(`Delete "${title}"?\n\nThis cannot be undone.`)) return;
  try {
    await api(`/api/admin/books/${bookId}`, 'DELETE');
    loadMetrics();
    loadAdminBooks();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: ADMINS
// ═══════════════════════════════════════════════════════════════════════════════
let allAdmins = [];

async function loadAdmins() {
  const body = document.getElementById('adminsTableBody');
  body.innerHTML = '<tr><td colspan="8" class="tc muted">Loading…</td></tr>';
  try {
    const d = await api('/api/admin/admins');
    allAdmins = d.admins || [];
    renderAdminsTable(allAdmins);
  } catch (e) {
    body.innerHTML =
      `<tr><td colspan="8" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

function renderAdminsTable(rows) {
  const body = document.getElementById('adminsTableBody');
  if (rows.length === 0) {
    body.innerHTML = '<tr><td colspan="8" class="tc muted">No admin accounts found.</td></tr>';
    return;
  }
  body.innerHTML = rows.map(a => {
    const statusClass = a.is_active ? 'active' : 'inactive';
    const statusLabel = a.is_active ? 'Active' : 'Inactive';
    const lastLogin   = a.last_login
      ? new Date(a.last_login).toLocaleString()
      : '<em class="muted">Never</em>';
    const isPrimary = a.admin_id === 'ADMIN-001';
    return `<tr>
      <td><code>${esc(a.admin_id)}</code></td>
      <td><strong>${esc(a.full_name)}</strong></td>
      <td style="font-size:.8rem">${esc(a.email)}</td>
      <td>${esc(a.phone || '—')}</td>
      <td><span class="badge ${esc(a.admin_role)}">${esc(a.admin_role.replace('_', ' '))}</span></td>
      <td><span class="badge ${statusClass}">${statusLabel}</span></td>
      <td style="font-size:.8rem;white-space:nowrap">${lastLogin}</td>
      <td style="white-space:nowrap;display:flex;gap:.35rem;align-items:center;flex-wrap:wrap">
        <button class="btn-ghost"
          style="padding:.25rem .6rem;font-size:.78rem"
          onclick="toggleAdminActive('${esc(a.admin_id)}', ${!a.is_active})"
          ${isPrimary ? 'disabled title="Cannot disable primary admin"' : ''}>
          ${a.is_active ? '🔒 Disable' : '✅ Enable'}
        </button>
        <button class="btn-ghost"
          style="padding:.25rem .6rem;font-size:.78rem;color:var(--danger);border-color:rgba(225,29,72,.4)"
          onclick="deleteAdmin('${esc(a.admin_id)}', '${esc(a.full_name)}')"
          ${isPrimary ? 'disabled title="Cannot delete primary admin"' : ''}>
          🗑 Delete
        </button>
      </td>
    </tr>`;
  }).join('');
}

async function toggleAdminActive(adminId, newState) {
  try {
    await api(`/api/admin/admins/${encodeURIComponent(adminId)}`, 'PATCH',
      { is_active: newState });
    await loadAdmins();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function deleteAdmin(adminId, name) {
  if (!confirm(`Delete admin "${name}" (${adminId})?\n\nThis cannot be undone.`)) return;
  try {
    await api(`/api/admin/admins/${encodeURIComponent(adminId)}`, 'DELETE');
    await loadAdmins();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// Add Admin Form
document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('addAdminForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    const msg = document.getElementById('adminAddMsg');
    msg.style.color = 'var(--muted)';
    msg.textContent = 'Creating…';
    const payload = {
      admin_id:   document.getElementById('a-id').value.trim(),
      full_name:  document.getElementById('a-name').value.trim(),
      email:      document.getElementById('a-email').value.trim(),
      password:   document.getElementById('a-password').value,
      phone:      document.getElementById('a-phone').value.trim() || null,
      admin_role: document.getElementById('a-role').value,
    };
    try {
      await api('/api/admin/admins', 'POST', payload);
      document.getElementById('addAdminForm').reset();
      msg.style.color = 'var(--primary)';
      msg.textContent = `✅ Admin "${payload.admin_id}" created!`;
      // Reload table if tab is open
      if (document.getElementById('tab-admins').classList.contains('active')) {
        loadAdmins();
      }
    } catch (err) {
      msg.style.color = 'var(--danger)';
      msg.textContent = '❌ ' + err.message;
    }
  });

  // Logs listeners
  document.getElementById('logActionFilter')
    ?.addEventListener('change', () => loadLogs(1));
  document.getElementById('logsRefreshBtn')
    ?.addEventListener('click', () => loadLogs(1));
});

// ═══════════════════════════════════════════════════════════════════════════════
// TAB: LOGS
// ═══════════════════════════════════════════════════════════════════════════════
async function loadLogs(page = 1) {
  const action = document.getElementById('logActionFilter')?.value || '';
  const body   = document.getElementById('logsTableBody');
  body.innerHTML = '<tr><td colspan="7" class="tc muted">Loading…</td></tr>';
  try {
    const qs = `page=${page}&per_page=30${action ? '&action=' + encodeURIComponent(action) : ''}`;
    const d  = await api(`/api/admin/logs?${qs}`);
    const logs = d.logs || [];

    body.innerHTML = logs.length === 0
      ? '<tr><td colspan="7" class="tc muted">No logs found.</td></tr>'
      : logs.map(l => `
          <tr>
            <td>${l.log_id}</td>
            <td>${l.student_id
              ? `<code>${esc(l.student_id)}</code>`
              : '<em class="muted">anon</em>'}</td>
            <td><code>${esc(l.action)}</code></td>
            <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
                title="${esc(l.detail || '')}">${esc(l.detail || '—')}</td>
            <td>${esc(l.ip_address || '—')}</td>
            <td><span class="badge ${esc(l.status)}">${esc(l.status)}</span></td>
            <td style="white-space:nowrap;font-size:.8rem">${new Date(l.created_at).toLocaleString()}</td>
          </tr>`).join('');

    const totalPages = Math.ceil((d.total || 0) / 30);
    document.getElementById('logsPagination').innerHTML =
      `<span class="muted">Page ${page}/${totalPages || 1} &nbsp;(${d.total} records)</span>` +
      (page > 1
        ? `<button class="btn-ghost" style="padding:.3rem .75rem" onclick="loadLogs(${page - 1})">← Prev</button>`
        : '') +
      (page < totalPages
        ? `<button class="btn-ghost" style="padding:.3rem .75rem" onclick="loadLogs(${page + 1})">Next →</button>`
        : '');
  } catch (e) {
    body.innerHTML =
      `<tr><td colspan="7" style="color:var(--danger);text-align:center">Error: ${esc(e.message)}</td></tr>`;
  }
}

// ── Utilities ─────────────────────────────────────────────────────────────────
function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

function fmt(val) {
  return parseFloat(val || 0).toFixed(2);
}

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
