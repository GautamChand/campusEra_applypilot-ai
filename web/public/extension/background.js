/* CampusEra ApplyPilot Session Bridge v2.0 — Background Service Worker */

const PLATFORMS = {
  LinkedIn: {
    domains: ['linkedin.com'],
    authNames: ['li_at'],
    loginUrl: 'https://www.linkedin.com/login',
    homeUrl: 'https://www.linkedin.com/feed/'
  },
  Google: {
    domains: ['google.com', 'accounts.google.com'],
    authNames: ['SID', 'SSID', 'SAPISID', '__Secure-1PSID', '__Secure-3PSID'],
    loginUrl: 'https://accounts.google.com/',
    homeUrl: 'https://myaccount.google.com/'
  },
  'Microsoft/Workday': {
    domains: ['microsoftonline.com', 'live.com', 'microsoft.com', 'myworkdayjobs.com', 'workday.com'],
    authNames: ['ESTSAUTH', 'ESTSAUTHPERSISTENT', 'ESTSAUTHLIGHT', 'MSISAuth', 'wday_vps_cookie', 'PLAY_SESSION'],
    loginUrl: 'https://login.microsoftonline.com/',
    homeUrl: 'https://myaccount.microsoft.com/'
  },
  Unstop: {
    domains: ['unstop.com'],
    ignoreNames: ['_ga', '_gid', '_fbp', 'country', '_gcl_au', 'cf_clearance', '__cf_bm'],
    loginUrl: 'https://unstop.com/login',
    homeUrl: 'https://unstop.com/'
  },
  Naukri: {
    domains: ['naukri.com'],
    ignoreNames: ['persona', '_t_ds', 'J', '_ga', '_gid', '_fbp', 'ak_bmsc', 'bm_sz', '_abck'],
    loginUrl: 'https://www.naukri.com/nlogin/login',
    homeUrl: 'https://www.naukri.com/mnjuser/homepage'
  }
};

const TRACKER_NAME_PREFIXES = ['_ga', '_gid', '_gat', '_fbp', '_gcl_', '_hj', 'AMCV', 'aam_', 'demdex', 'MUID'];
const TRACKER_DOMAINS = ['doubleclick.net', 'demdex.net', 'bing.com'];

let cookieDebounceTimer = null;
let lastSyncedHashByUser = {};

function mapSameSite(raw) {
  const s = String(raw || '').toLowerCase();
  if (s === 'no_restriction' || s === 'none') return 'None';
  if (s === 'strict') return 'Strict';
  return 'Lax';
}

function isExpired(cookie, nowSec) {
  return typeof cookie.expirationDate === 'number' && cookie.expirationDate > 0 && cookie.expirationDate < nowSec;
}

function isNoiseCookie(cookie) {
  const dom = (cookie.domain || '').toLowerCase();
  const name = cookie.name || '';
  if (TRACKER_DOMAINS.some(td => dom.includes(td))) return true;
  if (TRACKER_NAME_PREFIXES.some(p => name.startsWith(p))) return true;
  return false;
}

async function getStoredAuth() {
  return chrome.storage.local.get([
    'applypilot_token',
    'applypilot_api_url',
    'applypilot_user_id',
    'applypilot_custom_domains'
  ]);
}

async function setStoredAuth({ token, apiUrl, userId }) {
  const prev = await getStoredAuth();
  if (userId && prev.applypilot_user_id && prev.applypilot_user_id !== userId) {
    // Isolate sessions across ApplyPilot user switches
    lastSyncedHashByUser = {};
    await chrome.storage.local.remove(['applypilot_last_sync', 'applypilot_custom_domains']);
  }
  await chrome.storage.local.set({
    applypilot_token: token || '',
    applypilot_api_url: (apiUrl || '').replace(/\/+$/, ''),
    applypilot_user_id: userId || ''
  });
}

async function clearStoredAuth() {
  lastSyncedHashByUser = {};
  await chrome.storage.local.remove([
    'applypilot_token',
    'applypilot_api_url',
    'applypilot_user_id',
    'applypilot_last_sync'
  ]);
}

async function collectSupportedCookies(customDomains = []) {
  const nowSec = Date.now() / 1000;
  const domainSet = new Set();
  for (const cfg of Object.values(PLATFORMS)) {
    for (const d of cfg.domains) domainSet.add(d);
  }
  for (const cd of customDomains || []) {
    const clean = String(cd || '').trim().replace(/^https?:\/\//i, '').split('/')[0].replace(/^\./, '');
    if (clean) domainSet.add(clean);
  }

  const seen = new Map();
  for (const domain of domainSet) {
    try {
      const list = await chrome.cookies.getAll({ domain });
      for (const c of list) {
        if (isNoiseCookie(c) || isExpired(c, nowSec)) continue;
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
    } catch (_) {}
  }
  return Array.from(seen.values());
}

function summarizeLocalPlatforms(cookies, customDomains = []) {
  const nowSec = Date.now() / 1000;
  const summary = {};
  for (const [label, cfg] of Object.entries(PLATFORMS)) {
    const matching = cookies.filter(c => {
      const d = (c.domain || '').toLowerCase();
      return cfg.domains.some(pd => d.endsWith(pd) || d.includes(`.${pd}`) || d === pd);
    });
    let authed = false;
    let expiredFound = false;
    for (const c of matching) {
      if (isExpired(c, nowSec)) {
        if (cfg.authNames && cfg.authNames.includes(c.name)) expiredFound = true;
        continue;
      }
      if (cfg.authNames) {
        if (cfg.authNames.includes(c.name)) authed = true;
      } else {
        const ignores = cfg.ignoreNames || [];
        if (!ignores.includes(c.name) && (c.value || '').length >= 8) {
          authed = true;
        }
      }
    }
    summary[label] = {
      status: authed ? 'authenticated' : expiredFound ? 'session_expired' : 'not_connected',
      cookie_count: matching.length
    };
  }
  if ((customDomains || []).length > 0) {
    const customMatch = cookies.filter(c => {
      const d = (c.domain || '').toLowerCase();
      return customDomains.some(cd => d.includes(String(cd).toLowerCase()));
    });
    summary.Custom = {
      status: customMatch.length > 0 ? 'authenticated' : 'not_connected',
      cookie_count: customMatch.length
    };
  }
  return summary;
}

function computeCookieFingerprint(cookies) {
  return cookies
    .map(c => `${c.domain}:${c.name}:${Math.round(c.expirationDate || 0)}:${String(c.value || '').length}`)
    .sort()
    .join('|');
}

async function syncPortalsToBackend({ apiUrl, token, userId, customDomains, force = false } = {}) {
  const stored = await getStoredAuth();
  const effectiveToken = token || stored.applypilot_token;
  const effectiveApi = (apiUrl || stored.applypilot_api_url || '').replace(/\/+$/, '');
  const effectiveUser = userId || stored.applypilot_user_id || 'anon';
  const effectiveCustom = Array.isArray(customDomains) ? customDomains : (stored.applypilot_custom_domains || []);

  const cookies = await collectSupportedCookies(effectiveCustom);
  const localPlatforms = summarizeLocalPlatforms(cookies, effectiveCustom);

  if (!effectiveToken || !effectiveApi) {
    return {
      success: false,
      local_platforms: localPlatforms,
      error: 'Open ApplyPilot AI while signed in to pair your browser.'
    };
  }

  if (!cookies.length) {
    return {
      success: true,
      imported: 0,
      local_platforms: localPlatforms,
      message: 'No active portal sessions detected in Chrome yet.'
    };
  }

  const fp = computeCookieFingerprint(cookies);
  if (!force && lastSyncedHashByUser[effectiveUser] === fp) {
    return {
      success: true,
      skipped: true,
      imported: cookies.length,
      local_platforms: localPlatforms,
      message: 'Chrome sessions already synchronized.'
    };
  }

  const resp = await fetch(`${effectiveApi}/agent/import-cookies`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${effectiveToken}`
    },
    body: JSON.stringify({
      cookies,
      custom_domains: effectiveCustom,
      source: 'chrome_extension'
    })
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || !data.success) {
    return {
      success: false,
      local_platforms: localPlatforms,
      error: data.detail || data.error || `Sync failed (HTTP ${resp.status})`
    };
  }

  lastSyncedHashByUser[effectiveUser] = fp;
  await chrome.storage.local.set({
    applypilot_last_sync: {
      at: new Date().toISOString(),
      imported: data.imported || cookies.length,
      local_platforms: localPlatforms
    }
  });
  return {
    ...data,
    local_platforms: localPlatforms
  };
}

async function notifyApplyPilotTabs(type, payload) {
  try {
    const tabs = await chrome.tabs.query({
      url: [
        'https://campus-era-applypilot-ai.vercel.app/*',
        'http://localhost:3000/*'
      ]
    });
    for (const t of tabs) {
      if (t.id) {
        chrome.tabs.sendMessage(t.id, { type, payload }).catch(() => {});
      }
    }
  } catch (_) {}
}

// Automatically detect logins, logouts, or session refreshes on supported portals
chrome.cookies.onChanged.addListener((changeInfo) => {
  const c = changeInfo && changeInfo.cookie;
  if (!c || isNoiseCookie(c)) return;
  const dom = (c.domain || '').toLowerCase();
  const isTracked = Object.values(PLATFORMS).some(cfg => cfg.domains.some(pd => dom.includes(pd)));
  if (!isTracked) return;

  if (cookieDebounceTimer) clearTimeout(cookieDebounceTimer);
  cookieDebounceTimer = setTimeout(async () => {
    try {
      const res = await syncPortalsToBackend({ force: true });
      await notifyApplyPilotTabs('EXT_PORTAL_UPDATED', res);
    } catch (_) {}
  }, 750);
});

// In-tab form fill routine executed inside user's authenticated Chrome tab when requested
function domFillRoutine(profile, dryRun) {
  const norm = s => String(s || '').toLowerCase().trim();
  const mapVal = (label) => {
    const l = norm(label);
    if (!l) return null;
    if (l.includes('first name') || l === 'first_name') return profile.first_name;
    if (l.includes('last name') || l === 'last_name') return profile.last_name;
    if (l.includes('full name') || l === 'name') return `${profile.first_name || ''} ${profile.last_name || ''}`.trim();
    if (l.includes('email')) return profile.email;
    if (l.includes('phone') || l.includes('mobile')) return profile.phone;
    if (l.includes('linkedin')) return profile.linkedin;
    if (l.includes('github')) return profile.github;
    if (l.includes('website') || l.includes('portfolio')) return profile.website;
    if (l.includes('city')) return profile.city || profile.location;
    if (l.includes('location') || l.includes('address')) return profile.location || profile.address;
    if (l.includes('university') || l.includes('college') || l.includes('school')) return profile.university;
    if (l.includes('degree')) return profile.degree;
    if (l.includes('cgpa') || l.includes('gpa')) return profile.cgpa;
    if (l.includes('cover letter')) return profile.cover_letter;
    return null;
  };
  const setNative = (el, val) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    if (setter) setter.call(el, val);
    else el.value = val;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const filled = [];
  const controls = document.querySelectorAll('input:not([type="hidden"]):not([type="file"]):not([type="submit"]), textarea');
  for (const el of controls) {
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height || el.disabled || el.readOnly) continue;
    const id = el.id || '';
    const lbl = id ? (document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '') : '';
    const ctx = [lbl, el.getAttribute('aria-label'), el.placeholder, el.name, id].filter(Boolean).join(' ');
    const val = mapVal(ctx);
    if (val && !el.value) {
      setNative(el, String(val));
      filled.push(ctx.slice(0, 40));
    }
  }
  return {
    success: filled.length > 0,
    engine: 'chrome_tab_bridge',
    status: dryRun ? (filled.length ? 'dry_run_ready' : 'no_form_found') : (filled.length ? 'filled_in_tab' : 'no_form_found'),
    fields_filled: filled.length,
    filled_fields: filled,
    page_url: window.location.href
  };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || !msg.type) return false;

  if (msg.type === 'SAVE_AUTH') {
    setStoredAuth(msg).then(() => sendResponse({ ok: true }));
    return true;
  }

  if (msg.type === 'CLEAR_AUTH') {
    clearStoredAuth().then(() => sendResponse({ ok: true }));
    return true;
  }

  if (msg.type === 'SET_CUSTOM_DOMAINS') {
    chrome.storage.local.set({ applypilot_custom_domains: msg.domains || [] }).then(() => sendResponse({ ok: true }));
    return true;
  }

  if (msg.type === 'DETECT_LOCAL') {
    (async () => {
      const stored = await getStoredAuth();
      const custom = Array.isArray(msg.customDomains) ? msg.customDomains : (stored.applypilot_custom_domains || []);
      const cookies = await collectSupportedCookies(custom);
      sendResponse({
        success: true,
        local_platforms: summarizeLocalPlatforms(cookies, custom),
        cookie_count: cookies.length
      });
    })();
    return true;
  }

  if (msg.type === 'SYNC_PORTALS') {
    syncPortalsToBackend({
      apiUrl: msg.apiUrl,
      token: msg.token,
      userId: msg.userId,
      customDomains: msg.customDomains,
      force: Boolean(msg.force)
    }).then(sendResponse);
    return true;
  }

  if (msg.type === 'OPEN_PLATFORM') {
    (async () => {
      const cfg = PLATFORMS[msg.platform] || PLATFORMS.LinkedIn;
      const stored = await getStoredAuth();
      const cookies = await collectSupportedCookies(stored.applypilot_custom_domains || []);
      const summary = summarizeLocalPlatforms(cookies);
      const isAuthed = summary[msg.platform]?.status === 'authenticated';
      const targetUrl = msg.url || (isAuthed ? cfg.homeUrl : cfg.loginUrl);
      const tab = await chrome.tabs.create({ url: targetUrl, active: true });
      sendResponse({ success: true, tabId: tab.id, url: targetUrl });
    })();
    return true;
  }

  if (msg.type === 'EXECUTE_IN_TAB') {
    (async () => {
      try {
        const tab = await chrome.tabs.create({ url: msg.jobUrl, active: true });
        await new Promise(resolve => {
          const listener = (tid, info) => {
            if (tid === tab.id && info.status === 'complete') {
              chrome.tabs.onUpdated.removeListener(listener);
              resolve();
            }
          };
          chrome.tabs.onUpdated.addListener(listener);
          setTimeout(() => { chrome.tabs.onUpdated.removeListener(listener); resolve(); }, 15000);
        });
        await new Promise(r => setTimeout(r, 1500));
        const [{ result }] = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func: domFillRoutine,
          args: [msg.profile || {}, Boolean(msg.dryRun)]
        });
        sendResponse(result || { success: false, status: 'error', error: 'No form response from tab' });
      } catch (err) {
        sendResponse({ success: false, status: 'error', error: err?.message || 'Tab execution failed' });
      }
    })();
    return true;
  }

  return false;
});
