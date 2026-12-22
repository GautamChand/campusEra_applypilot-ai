const statusEl = document.getElementById('status');
const pillsEl = document.getElementById('pills');

function showStatus(msg, ok) {
  statusEl.textContent = msg;
  statusEl.className = ok ? 'ok' : 'err';
  statusEl.style.display = 'block';
}

function renderPills(localPlatforms) {
  pillsEl.innerHTML = '';
  for (const [name, info] of Object.entries(localPlatforms || {})) {
    const span = document.createElement('span');
    const isOk = info?.status === 'authenticated';
    span.className = `pill${isOk ? ' ok' : ''}`;
    span.textContent = `${name}: ${isOk ? 'Ready' : info?.status === 'session_expired' ? 'Expired' : 'Off'}`;
    pillsEl.appendChild(span);
  }
}

chrome.runtime.sendMessage({ type: 'DETECT_LOCAL' }, (res) => {
  if (res?.local_platforms) renderPills(res.local_platforms);
});

document.getElementById('syncAll').addEventListener('click', () => {
  showStatus('Synchronizing authenticated Chrome sessions...', true);
  chrome.runtime.sendMessage({ type: 'SYNC_PORTALS', force: true }, (res) => {
    if (res?.local_platforms) renderPills(res.local_platforms);
    if (res && res.success) {
      showStatus(res.message || `Synced ${res.imported} cookies cleanly!`, true);
    } else {
      showStatus(res?.error || 'Open ApplyPilot AI once while signed in to pair.', false);
    }
  });
});

document.getElementById('openApp').addEventListener('click', () => {
  chrome.tabs.create({ url: 'https://campus-era-applypilot-ai.vercel.app/agent' });
});
