/**
 * SSUET Digital Library — Shared Frontend Helpers v3.0
 * Loaded on every page (except index.html and dashboard.html which inline these).
 */

const API_BASE = '';

async function api(path, method = 'GET', body) {
  const headers = { 'Content-Type': 'application/json' };
  const token = localStorage.getItem('token');
  if (token) headers['Authorization'] = 'Bearer ' + token;

  const res  = await fetch(API_BASE + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.success === false) {
    // 401 → force logout
    if (res.status === 401) {
      localStorage.clear();
      location.href = '/login';
      return;
    }
    throw new Error(data.error || 'HTTP ' + res.status);
  }
  return data;
}

function requireAuth() {
  if (!localStorage.getItem('token')) {
    location.href = '/login';
  }
}

function getStudent() {
  return JSON.parse(localStorage.getItem('student') || 'null');
}

function getRole() {
  const stu = getStudent();
  return stu ? (stu.role || 'student') : 'student';
}

function requireRole(...roles) {
  requireAuth();
  if (!roles.includes(getRole())) {
    location.href = '/dashboard.html';
  }
}

async function handleLogout() {
  try {
    await api('/api/auth/logout', 'POST');
  } catch (err) {
    console.warn('Logout API failed, clearing locally.', err);
  } finally {
    localStorage.clear();
    location.href = '/login';
  }
}

/** Render nav links on any page that has id="navLinks" */
function renderNav(activePage) {
  const nav = document.getElementById('navLinks');
  if (!nav) return;
  const role = getRole();
  let links = `
    <a href="/dashboard.html" ${activePage==='dashboard'?'class="active"':''}>Dashboard</a>
    <a href="/scan.html"      ${activePage==='scan'?'class="active"':''}>Scan QR</a>
    <a href="/books.html"     ${activePage==='books'?'class="active"':''}>Books</a>
    <a href="/return.html"    ${activePage==='return'?'class="active"':''}>Return</a>
    <a href="/fine.html"      ${activePage==='fine'?'class="active"':''}>Fines</a>
    <a href="/notification.html" ${activePage==='notification'?'class="active"':''}>Alerts</a>
    <a href="/transaction.html"  ${activePage==='transaction'?'class="active"':''}>History</a>`;
  if (role === 'admin') {
    links += `<a href="/admin.html" class="admin-nav-btn${activePage==='admin'?' active':''}" >⚙ Admin</a>`;
  }
  links += `<a href="#" id="logoutBtn">Logout</a>`;
  nav.innerHTML = links;
  document.getElementById('logoutBtn').addEventListener('click', e => {
    e.preventDefault(); handleLogout();
  });
}

/** Inject student name into any element with id="stuNameBadge" */
function renderStudentBadge() {
  const el  = document.getElementById('stuNameBadge');
  const stu = getStudent();
  if (el && stu) el.textContent = stu.name + ' (' + stu.department + ')';
}
