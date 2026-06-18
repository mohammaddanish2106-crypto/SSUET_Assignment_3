window.addEventListener('load', () => {
  requireAuth();
  renderNav('scan');
});

const resultEl = document.getElementById('result');
const qrInput  = document.getElementById('qrInput');
const issueBtn = document.getElementById('issueBtn');

function showResult(html, kind) {
  if (!resultEl) return;
  resultEl.style.display = 'block';
  const styles = {
    success: { border: '#6ee7b7', bg: '#f0fdf4' },
    error:   { border: '#f87171', bg: '#fff5f5' },
    '':      { border: '#e5e7eb', bg: '#f9fafb' },
  };
  const s = styles[kind] || styles[''];
  resultEl.style.borderLeft  = `4px solid ${s.border}`;
  resultEl.style.background  = s.bg;
  resultEl.style.borderRadius = '8px';
  resultEl.style.padding     = '1rem 1.2rem';
  resultEl.innerHTML         = html;
}

async function issueByCode(code) {
  const trimmed = (code || '').trim();
  if (!trimmed) { showResult('Please enter or scan a QR code.', 'error'); return; }
  qrInput.value    = trimmed;
  issueBtn.disabled = true;
  showResult('Issuing book…', '');
  try {
    const data = await api('/api/issue', 'POST', { qr_code: trimmed });
    showResult(
      `✅ <strong>${data.book.title}</strong> by ${data.book.author}<br>
       Due: <strong>${new Date(data.due_date).toLocaleDateString()}</strong><br>
       Transaction: <code>${data.transaction_id}</code>`,
      'success'
    );
  } catch (err) {
    showResult(`❌ ${err.message}`, 'error');
  } finally {
    issueBtn.disabled = false;
  }
}

function onScanSuccess(decodedText) {
  issueByCode(decodedText);
  if (html5QrCode) html5QrCode.stop().catch(() => {});
}

issueBtn.addEventListener('click', () => issueByCode(qrInput.value));
qrInput.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); issueByCode(qrInput.value); }
});

let html5QrCode = null;
if (typeof Html5Qrcode !== 'undefined') {
  html5QrCode = new Html5Qrcode('reader');
  Html5Qrcode.getCameras()
    .then(devices => {
      if (!devices || !devices.length) {
        showResult('No camera found. Use manual entry above.', 'error');
        return;
      }
      return html5QrCode.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: 250 },
        onScanSuccess
      );
    })
    .catch(err => {
      console.warn('Camera unavailable:', err);
      showResult('Camera unavailable — use the manual entry field above.', 'error');
    });
}
