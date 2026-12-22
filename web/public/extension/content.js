/* CampusEra ApplyPilot Session Bridge v2.0 — Web App Bridge */
(function () {
  function readAuthFromPage() {
    try {
      const token = window.localStorage.getItem('ht_access_token') || '';
      const rawUser = window.localStorage.getItem('ht_user');
      let userId = '';
      if (rawUser) {
        try { userId = JSON.parse(rawUser)?.id || ''; } catch (_) {}
      }
      const apiUrl = window.__APPLYPILOT_API_URL__ || 'https://85-211-192-113.sslip.io/api/v1';
      return { token, userId, apiUrl };
    } catch (_) {
      return { token: '', userId: '', apiUrl: 'https://85-211-192-113.sslip.io/api/v1' };
    }
  }

  function pairAndAutoSync(force = false) {
    const auth = readAuthFromPage();
    if (!auth.token) {
      chrome.runtime.sendMessage({ type: 'CLEAR_AUTH' }).catch(() => {});
      return;
    }
    chrome.runtime.sendMessage({ type: 'SAVE_AUTH', ...auth }, () => {
      chrome.runtime.sendMessage(
        { type: 'SYNC_PORTALS', ...auth, force },
        (res) => {
          if (res) {
            window.postMessage({ source: 'applypilot-ext', type: 'EXT_SYNC_RESULT', payload: res }, '*');
          }
        }
      );
    });
  }

  window.postMessage({ source: 'applypilot-ext', type: 'EXT_READY', version: '2.0.0' }, '*');
  pairAndAutoSync(false);

  chrome.runtime.onMessage.addListener((msg) => {
    if (!msg || !msg.type) return;
    if (msg.type === 'EXT_PORTAL_UPDATED') {
      window.postMessage({ source: 'applypilot-ext', type: 'EXT_PORTAL_UPDATED', payload: msg.payload }, '*');
    }
  });

  window.addEventListener('message', (event) => {
    if (event.source !== window || !event.data || event.data.source !== 'applypilot-web') return;
    const d = event.data;

    if (d.type === 'EXT_PING') {
      if (d.apiUrl) window.__APPLYPILOT_API_URL__ = d.apiUrl;
      if (d.token) {
        chrome.runtime.sendMessage({ type: 'SAVE_AUTH', token: d.token, apiUrl: d.apiUrl, userId: d.userId || '' }).catch(() => {});
      }
      window.postMessage({ source: 'applypilot-ext', type: 'EXT_READY', version: '2.0.0' }, '*');
      return;
    }

    if (d.type === 'EXT_SYNC_PORTALS') {
      chrome.runtime.sendMessage(
        {
          type: 'SYNC_PORTALS',
          apiUrl: d.apiUrl,
          token: d.token,
          userId: d.userId,
          customDomains: d.customDomains,
          force: Boolean(d.force)
        },
        (res) => {
          window.postMessage(
            { source: 'applypilot-ext', type: 'EXT_SYNC_RESULT', requestId: d.requestId, payload: res || { success: false, error: chrome.runtime.lastError?.message || 'Extension offline' } },
            '*'
          );
        }
      );
      return;
    }

    if (d.type === 'EXT_DETECT_LOCAL') {
      chrome.runtime.sendMessage({ type: 'DETECT_LOCAL', customDomains: d.customDomains }, (res) => {
        window.postMessage({ source: 'applypilot-ext', type: 'EXT_LOCAL_STATUS', requestId: d.requestId, payload: res }, '*');
      });
      return;
    }

    if (d.type === 'EXT_OPEN_PLATFORM') {
      chrome.runtime.sendMessage({ type: 'OPEN_PLATFORM', platform: d.platform, url: d.url }, (res) => {
        window.postMessage({ source: 'applypilot-ext', type: 'EXT_OPEN_RESULT', requestId: d.requestId, payload: res }, '*');
      });
      return;
    }

    if (d.type === 'EXT_SET_CUSTOM_DOMAINS') {
      chrome.runtime.sendMessage({ type: 'SET_CUSTOM_DOMAINS', domains: d.domains || [] }).catch(() => {});
      return;
    }

    if (d.type === 'EXT_EXECUTE_IN_TAB') {
      chrome.runtime.sendMessage(
        { type: 'EXECUTE_IN_TAB', jobUrl: d.jobUrl, profile: d.profile, dryRun: Boolean(d.dryRun) },
        (res) => {
          window.postMessage({ source: 'applypilot-ext', type: 'EXT_TAB_RESULT', requestId: d.requestId, payload: res }, '*');
        }
      );
    }
  });
})();
