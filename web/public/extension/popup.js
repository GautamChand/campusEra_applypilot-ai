const statusEl = document.getElementById('status');

function showStatus(msg, ok) {
  statusEl.textContent = msg;
  statusEl.className = ok ? 'ok' : 'err';
  statusEl.style.display = 'block';
}

document.getElementById('syncTab').addEventListener('click', () => {
  showStatus('Syncing active tab cookies...', true);
  chrome.runtime.sendMessage({ type: 'SYNC_ACTIVE_TAB' }, (res) => {
    if (res && res.success) {
      showStatus(`Synced ${res.imported} cookies (${res.domain || 'tab'})!`, true);
    } else {
      showStatus(res?.error || 'Could not sync tab.', false);
    }
  });
});

document.getElementById('syncAll').addEventListener('click', () => {
  showStatus('Collecting job portal cookies...', true);
  chrome.runtime.sendMessage({ type: 'SYNC_PORTALS', includeActiveTab: true }, (res) => {
    if (res && res.success) {
      showStatus(res.message || `Synced ${res.imported} portal cookies!`, true);
    } else {
      showStatus(res?.error || 'Sync failed.', false);
    }
  });
});
