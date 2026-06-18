const form    = document.getElementById('signupForm');
const errEl   = document.getElementById('err');
const signBtn = document.getElementById('signupBtn');

form.addEventListener('submit', async e => {
  e.preventDefault();
  errEl.textContent = '';

  const name     = document.getElementById('name').value.trim();
  const sid      = document.getElementById('student_id').value.trim();
  const email    = document.getElementById('email').value.trim();
  const semester = parseInt(document.getElementById('semester').value, 10);
  const password = document.getElementById('password').value;
  const confirm  = document.getElementById('confirm_password').value;

  if (password !== confirm) {
    errEl.textContent = 'Passwords do not match!';
    return;
  }
  if (password.length < 8) {
    errEl.textContent = 'Password must be at least 8 characters.';
    return;
  }

  signBtn.disabled    = true;
  signBtn.textContent = 'Creating…';

  try {
    const res = await fetch('/api/auth/signup', {
      method:  'POST',
      headers: {'Content-Type':'application/json'},
      body:    JSON.stringify({name, student_id: sid, email, password, semester}),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Signup failed');
    location.href = '/login';
  } catch (ex) {
    errEl.textContent   = ex.message;
    signBtn.disabled    = false;
    signBtn.textContent = 'Create Account';
  }
});
