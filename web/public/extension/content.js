// Bridge between CampusEra ApplyPilot web page and extension background worker
(function () {
  function pushTokenToExtension() {
    try {
      const token = window.localStorage.getItem('ht_access_token') || '';
      const configuredApi = window.__APPLYPILOT_API_URL__ || '';
      if (token) {
        chrome.runtime.sendMessage({
          type: 'SAVE_AUTH',
          token,
          apiUrl: configuredApi || 'https://85-211-192-113.sslip.io/api/v1'
        });
      }
    } catch (_) {}
  }

  // Announce readiness so the Portal Sessions page switches to 1-Click Sync mode
  window.postMessage({ source: 'applypilot-ext', type: 'EXT_READY', version: '1.0.0' }, '*');
  pushTokenToExtension();

  window.addEventListener('message', (event) => {
    if (event.source !== window || !event.data || event.data.source !== 'applypilot-web') return;

    if (event.data.type === 'EXT_PING') {
      if (event.data.apiUrl && event.data.token) {
        chrome.runtime.sendMessage({
          type: 'SAVE_AUTH',
          token: event.data.token,
          apiUrl: event.data.apiUrl
        });
      }
      window.postMessage({ source: 'applypilot-ext', type: 'EXT_READY', version: '1.0.0' }, '*');
      return;
    }

    if (event.data.type === 'EXT_SYNC_COOKIES') {
      chrome.runtime.sendMessage(
        {
          type: 'SYNC_PORTALS',
          apiUrl: event.data.apiUrl,
          token: event.data.token,
          domains: event.data.domains || null,
          includeActiveTab: true
        },
        (response) => {
          window.postMessage(
            {
              source: 'applypilot-ext',
              type: 'EXT_SYNC_RESULT',
              payload: response || { success: false, error: chrome.runtime.lastError?.message || 'Extension did not respond' }
            },
            '*'
          );
        }
      );
    }
  });
})();
