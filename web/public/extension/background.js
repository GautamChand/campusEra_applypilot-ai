const DEFAULT_PORTAL_DOMAINS = [
  'linkedin.com',
  'google.com',
  'accounts.google.com',
  'microsoft.com',
  'live.com',
  'login.microsoftonline.com',
  'myworkdayjobs.com',
  'workday.com',
  'naukri.com',
  'unstop.com',
  'internshala.com',
  'greenhouse.io',
  'lever.co',
  'ashbyhq.com',
  'smartrecruiters.com',
  'eightfold.ai'
];

function mapSameSite(raw) {
  const s = String(raw || '').toLowerCase();
  if (s === 'no_restriction' || s === 'none') return 'None';
  if (s === 'strict') return 'Strict';
  return 'Lax';
}

async function collectCookiesForDomains(domains) {
  const seen = new Map();
  for (const domain of domains) {
    try {
      const list = await chrome.cookies.getAll({ domain });
      for (const c of list) {
        const key = `${c.name}|${c.domain}|${c.path || '/'}`;
        const sameSite = mapSameSite(c.sameSite);
        seen.set(key, {
          name: c.name,
          value: c.value,
          domain: c.domain,
          path: c.path || '/',
          secure: sameSite === 'None' ? true : Boolean(c.secure),
          httpOnly: Boolean(c.httpOnly),
          sameSite,
          expirationDate: c.expirationDate || undefined
        });
      }
    } catch (_) {
      // Ignore inaccessible domain query
    }
  }
  return Array.from(seen.values());
}

async function uploadCookies(apiUrl, token, domains) {
  const cookies = await collectCookiesForDomains(domains);
  if (!cookies.length) {
    return {
      success: false,
      error: 'No logged-in portal cookies found in Chrome yet. Log into LinkedIn or a portal tab first, then try again.'
    };
  }
  const base = String(apiUrl || '').replace(/\/+$/, '');
  const resp = await fetch(`${base}/agent/import-cookies`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ cookies })
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    return {
      success: false,
      error: data.detail || data.error || `Server returned HTTP ${resp.status}`
    };
  }
  return data;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || !msg.type) return false;

  if (msg.type === 'SAVE_AUTH') {
    chrome.storage.local.set({
      applypilot_token: msg.token || '',
      applypilot_api_url: msg.apiUrl || ''
    }).then(() => sendResponse({ ok: true }));
    return true;
  }

  if (msg.type === 'SYNC_PORTALS') {
    (async () => {
      const stored = await chrome.storage.local.get(['applypilot_token', 'applypilot_api_url']);
      const token = msg.token || stored.applypilot_token;
      const apiUrl = msg.apiUrl || stored.applypilot_api_url;
      if (!token || !apiUrl) {
        sendResponse({
          success: false,
          error: 'Open ApplyPilot AI once while signed in so the extension pairs automatically.'
        });
        return;
      }

      const domains = new Set(Array.isArray(msg.domains) && msg.domains.length ? msg.domains : DEFAULT_PORTAL_DOMAINS);
      if (msg.includeActiveTab) {
        try {
          const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
          if (activeTab?.url && activeTab.url.startsWith('http')) {
            const host = new URL(activeTab.url).hostname.replace(/^www\./, '');
            if (host) domains.add(host);
          }
        } catch (_) {}
      }

      const result = await uploadCookies(apiUrl, token, Array.from(domains));
      sendResponse(result);
    })();
    return true;
  }

  if (msg.type === 'SYNC_ACTIVE_TAB') {
    (async () => {
      const stored = await chrome.storage.local.get(['applypilot_token', 'applypilot_api_url']);
      const token = stored.applypilot_token;
      const apiUrl = stored.applypilot_api_url;
      if (!token || !apiUrl) {
        sendResponse({
          success: false,
          error: 'Sign in on ApplyPilot AI first so the extension pairs with your account.'
        });
        return;
      }
      const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!activeTab?.url || !activeTab.url.startsWith('http')) {
        sendResponse({ success: false, error: 'Open a portal tab (e.g. LinkedIn, Workday, campus portal) first.' });
        return;
      }
      const host = new URL(activeTab.url).hostname;
      const parts = host.split('.');
      const rootDomain = parts.length >= 2 ? parts.slice(-2).join('.') : host;
      const result = await uploadCookies(apiUrl, token, [host, rootDomain]);
      sendResponse({ ...result, domain: rootDomain });
    })();
    return true;
  }

  return false;
});
