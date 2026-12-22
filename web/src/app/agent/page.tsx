'use client';

import { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import api, { agentAPI, authAPI, clearTokens, getApiUrl } from '@/lib/api';
import { useDarkMode } from '@/components/CampusThemeSync';
import InfoTip from '@/components/InfoTip';
import { AutoBoltIcon, SemiSlidersIcon, ControlShieldIcon, TargetFormIcon, TrashIcon, SunIcon, MoonIcon } from '@/components/AgentIcons';

type AgentTab = 'modes' | 'profile' | 'mailbox' | 'setup' | 'pending' | 'history';

interface ScannedJob {
  id: string;
  email_subject: string;
  sender_email?: string;
  job_title?: string;
  company?: string;
  skills: string[];
  deadline?: string;
  days_until_deadline?: number;
  apply_email?: string;
  apply_link?: string;
  job_type?: string;
  location?: string;
  stipend?: string;
  match_score: number;
  matching_skills: string[];
  status: string;
  ask_expires_at?: string;
}

interface ApplicationLog {
  id: string;
  job_title: string;
  company: string;
  applied_to_email: string;
  apply_url?: string;
  mode_used?: string;
  match_score: number;
  status: string;
  error_message?: string;
  applied_at?: string;
}

interface VaultDoc {
  id: string;
  doc_type: string;
  label: string;
  filename: string;
  file_url: string;
  uploaded_at: string;
}

const DOC_TYPE_LABELS: Record<string, string> = {
  marksheet_10: '10th Marksheet',
  marksheet_12: '12th Marksheet',
  marksheet_degree: 'College / Semester Marksheet',
  govt_id: 'Govt ID (Aadhaar / PAN / Passport)',
  resume: 'Extra Resume',
  other: 'Other Supporting Doc',
};

export default function AgentPage() {
  const router = useRouter();
  const docFileRef = useRef<HTMLInputElement>(null);
  const { dark, toggle: toggleDark } = useDarkMode();

  const [tab, setTab] = useState<AgentTab>('modes');
  const [userRole, setUserRole] = useState<string>('student');
  const [mailConnected, setMailConnected] = useState(false);
  const [mailProvider, setMailProvider] = useState<'gmail' | 'outlook'>('gmail');
  const [email, setEmail] = useState('');
  const [appPassword, setAppPassword] = useState('');
  const [showAppPassword, setShowAppPassword] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [sinceDays, setSinceDays] = useState(7);
  const [settings, setSettings] = useState<any>(null);
  const [oauthStatus, setOauthStatus] = useState({ google_configured: false, microsoft_configured: false });

  // Notifications
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Modes (3) + Direct URL Form Test
  const [selectedMode, setSelectedMode] = useState<'silent' | 'smart' | 'manual'>('smart');
  const [waitHours, setWaitHours] = useState<number>(4);
  const [dailyLimit, setDailyLimit] = useState<number>(10);
  const [agentActive, setAgentActive] = useState<boolean>(true);
  const [savingMode, setSavingMode] = useState(false);
  const [runningAuto, setRunningAuto] = useState(false);

  // Direct URL Form Fill (supports Greenhouse, Lever, Workday + AI HTML/CSS Extractor)
  const [directUrl, setDirectUrl] = useState('');
  const [directCompany, setDirectCompany] = useState('');
  const [directTitle, setDirectTitle] = useState('');
  const [directRunning, setDirectRunning] = useState(false);
  const [directResult, setDirectResult] = useState<any>(null);

  // Job Profile + Document Vault
  const [profile, setProfile] = useState<Record<string, any>>({});
  const [govtIdNumberInput, setGovtIdNumberInput] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);
  const [syncingResume, setSyncingResume] = useState(false);
  const [documents, setDocuments] = useState<VaultDoc[]>([]);
  const [docType, setDocType] = useState('marksheet_10');
  const [docLabel, setDocLabel] = useState('');
  const [docFile, setDocFile] = useState<File | null>(null);
  const [uploadingDoc, setUploadingDoc] = useState(false);

  // Portal Sessions (Existing-Browser Session Reuse via Chrome Session Bridge)
  const [browserStatus, setBrowserStatus] = useState<{
    has_sessions: boolean;
    has_valid_sessions?: boolean;
    portals: Record<string, boolean>;
    portal_details?: Record<string, { status: string; session_available: boolean; last_validated_at?: string | null; expires_at?: string | null; cookie_count?: number }>;
    cookie_count?: number;
    custom_domains?: string[];
  } | null>(null);
  const [extConnected, setExtConnected] = useState(false);
  const [extVersion, setExtVersion] = useState('');
  const [localPlatforms, setLocalPlatforms] = useState<Record<string, { status: string; cookie_count?: number }>>({});
  const [customDomainInput, setCustomDomainInput] = useState('');
  const [validatingPortal, setValidatingPortal] = useState<string | null>(null);
  const [pendingResumeJob, setPendingResumeJob] = useState<{ jobId: string; action: 'dry_run' | 'approve' } | null>(null);
  const syncResolverRef = useRef<((res: any) => void) | null>(null);

  // Scanned Jobs & Application Log
  const [pendingJobs, setPendingJobs] = useState<ScannedJob[]>([]);
  const [scannedJobs, setScannedJobs] = useState<ScannedJob[]>([]);
  const [applications, setApplications] = useState<ApplicationLog[]>([]);
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [dryRunResult, setDryRunResult] = useState<Record<string, any>>({});
  const [liveProgress, setLiveProgress] = useState<{ active: boolean; stage: string; step: string; detail: string } | null>(null);

  useEffect(() => {
    if (!applyingId && !directRunning) {
      setLiveProgress(null);
      return;
    }
    let cancelled = false;
    let inFlight = false;
    setLiveProgress({ active: true, stage: '1/5', step: 'Starting browser agent...', detail: '' });
    const poll = async () => {
      if (inFlight || cancelled) return;
      inFlight = true;
      try {
        const { data } = await agentAPI.getProgress();
        if (!cancelled && data) setLiveProgress(data);
      } catch {}
      finally {
        inFlight = false;
      }
    };
    const timer = setInterval(poll, 2500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [applyingId, directRunning]);

  useEffect(() => {
    const storedUser = localStorage.getItem('ht_user');
    if (!storedUser) {
      router.push('/login');
      return;
    }
    try {
      setUserRole(JSON.parse(storedUser).role || 'student');
    } catch {}

    const params = new URLSearchParams(window.location.search);
    const reqTab = params.get('tab') as AgentTab | null;
    if (reqTab && ['modes', 'profile', 'mailbox', 'setup', 'pending', 'history'].includes(reqTab)) {
      setTab(reqTab);
    }

    loadAll();
    authAPI.oauthStatus().then(({ data }) => setOauthStatus(data)).catch(() => {});

    // Wire Chrome Session Bridge event channel
    if (typeof window !== 'undefined') {
      (window as any).__APPLYPILOT_API_URL__ = getApiUrl();
      const pingExt = () => {
        const token = localStorage.getItem('ht_access_token') || '';
        let userId = '';
        try { userId = JSON.parse(localStorage.getItem('ht_user') || '{}').id || ''; } catch {}
        window.postMessage({ source: 'applypilot-web', type: 'EXT_PING', token, userId, apiUrl: getApiUrl() }, '*');
      };
      const onExtMsg = (event: MessageEvent) => {
        if (event.source !== window || !event.data || event.data.source !== 'applypilot-ext') return;
        const msg = event.data;
        if (msg.type === 'EXT_READY') {
          setExtConnected(true);
          setExtVersion(msg.version || '2.0.0');
          window.postMessage({ source: 'applypilot-web', type: 'EXT_DETECT_LOCAL' }, '*');
        } else if (msg.type === 'EXT_LOCAL_STATUS' && msg.payload?.local_platforms) {
          setLocalPlatforms(msg.payload.local_platforms);
        } else if (msg.type === 'EXT_SYNC_RESULT') {
          if (msg.payload?.local_platforms) setLocalPlatforms(msg.payload.local_platforms);
          if (msg.payload?.status) setBrowserStatus(msg.payload.status);
          else loadBrowserStatus();
          if (syncResolverRef.current) {
            const fn = syncResolverRef.current;
            syncResolverRef.current = null;
            fn(msg.payload);
          }
        } else if (msg.type === 'EXT_PORTAL_UPDATED') {
          if (msg.payload?.local_platforms) setLocalPlatforms(msg.payload.local_platforms);
          if (msg.payload?.status) setBrowserStatus(msg.payload.status);
          else loadBrowserStatus();
          if (msg.payload?.success && msg.payload?.imported > 0) {
            setSuccess('Detected authenticated Chrome session update — synced cleanly to your Job Agent.');
          }
        }
      };
      window.addEventListener('message', onExtMsg);
      pingExt();
      const tPing = setTimeout(pingExt, 800);
      return () => {
        clearTimeout(tPing);
        window.removeEventListener('message', onExtMsg);
      };
    }
  }, [router]);

  const loadAll = async () => {
    await Promise.all([
      loadSettings(),
      loadJobProfile(),
      loadPendingJobs(),
      loadApplications(),
      loadBrowserStatus(),
    ]);
  };

  const loadSettings = async () => {
    try {
      const { data } = await agentAPI.getSettings();
      setMailConnected(Boolean(data.mail_connected ?? data.connected));
      if (data.settings) {
        setSettings(data.settings);
        setSelectedMode((data.settings.mode as any) || 'smart');
        setWaitHours(data.settings.auto_apply_delay_hours ?? Math.max(1, Math.round((data.settings.auto_apply_delay_minutes || 240) / 60)));
        setDailyLimit(data.settings.daily_limit || 10);
        setAgentActive(data.settings.is_active ?? true);
      }
    } catch {}
  };

  const loadJobProfile = async () => {
    try {
      const { data } = await agentAPI.getProfile();
      setProfile(data.profile || {});
      setDocuments(data.documents || []);
    } catch {}
  };

  const loadPendingJobs = async () => {
    try {
      const { data } = await agentAPI.getPendingJobs();
      setPendingJobs(data.jobs || []);
    } catch {}
  };

  const loadApplications = async () => {
    try {
      const { data } = await agentAPI.getApplications();
      setApplications(data.applications || []);
    } catch {}
  };

  const loadBrowserStatus = async () => {
    try {
      const { data } = await agentAPI.browserStatus();
      setBrowserStatus(data);
      if (Array.isArray(data?.custom_domains) && data.custom_domains.length && !customDomainInput) {
        setCustomDomainInput(data.custom_domains[0]);
      }
    } catch {}
  };

  const syncChromeSessions = (force = false): Promise<any> => {
    if (!extConnected || typeof window === 'undefined') return Promise.resolve(null);
    return new Promise(resolve => {
      const timer = setTimeout(() => {
        if (syncResolverRef.current) {
          syncResolverRef.current = null;
          resolve(null);
        }
      }, 3000);
      syncResolverRef.current = (res) => {
        clearTimeout(timer);
        resolve(res);
      };
      const token = localStorage.getItem('ht_access_token') || '';
      let userId = '';
      try { userId = JSON.parse(localStorage.getItem('ht_user') || '{}').id || ''; } catch {}
      window.postMessage(
        {
          source: 'applypilot-web',
          type: 'EXT_SYNC_PORTALS',
          token,
          userId,
          apiUrl: getApiUrl(),
          customDomains: browserStatus?.custom_domains || [],
          force,
        },
        '*'
      );
    });
  };

  const handleSaveModeSettings = async (overrideMode?: 'silent' | 'smart' | 'manual') => {
    const modeToSave = overrideMode || selectedMode;
    setSavingMode(true);
    setError('');
    try {
      await agentAPI.updateSettings({
        mode: modeToSave,
        auto_apply_delay_hours: waitHours,
        daily_limit: dailyLimit,
        is_active: agentActive,
      });
      setSelectedMode(modeToSave);
      setSuccess(`Saved mode: ${modeToSave === 'silent' ? 'Total Automation' : modeToSave === 'smart' ? `Semi Mode (${waitHours}h wait)` : 'Total Control'} · Limit: ${dailyLimit}/day`);
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save mode settings.');
    } finally {
      setSavingMode(false);
    }
  };

  const handleRunAutoNow = async () => {
    setRunningAuto(true);
    setError('');
    try {
      const { data } = await agentAPI.runAutoApply();
      if (data.success) {
        setSuccess(`Auto-apply finished (${data.processed || 0} form(s) submitted).`);
        loadPendingJobs();
        loadApplications();
      } else {
        setError(data.message || 'Auto-apply disabled in Total Control mode.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Auto-apply run failed.');
    } finally {
      setRunningAuto(false);
    }
  };

  const handleDirectUrlRun = async (dryRun: boolean) => {
    if (!directUrl.trim().startsWith('http')) {
      setError('Enter a valid https:// job form link first.');
      return;
    }
    setDirectRunning(true);
    setError('');
    setSuccess('');
    setDirectResult(null);
    try {
      await syncChromeSessions(false);
      const { data } = await agentAPI.applyUrl({
        job_url: directUrl.trim(),
        company: directCompany.trim(),
        job_title: directTitle.trim(),
        dry_run: dryRun,
      });
      setDirectResult(data);
      if (data.success) {
        setSuccess(dryRun ? `Previewed via ${data.engine} (${data.fields_filled || 0} fields mapped).` : `Application submitted via ${data.engine}!`);
        if (!dryRun) loadApplications();
      } else {
        setError(data.message || data.error || 'Could not fill form cleanly.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Direct form apply failed.');
    } finally {
      setDirectRunning(false);
    }
  };

  const handleSaveProfile = async () => {
    setSavingProfile(true);
    setError('');
    try {
      const payload = { ...profile };
      if (govtIdNumberInput.trim()) {
        payload.govt_id_number = govtIdNumberInput.trim();
      }
      const { data } = await agentAPI.saveProfile(payload);
      setProfile(data.profile || {});
      setGovtIdNumberInput('');
      setSuccess('Job Profile saved! All form engines & Resume Builder will use these details.');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save Job Profile.');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSyncFromResume = async () => {
    setSyncingResume(true);
    setError('');
    try {
      const { data } = await agentAPI.syncProfileFromResume();
      setProfile(data.profile || {});
      setSuccess(data.message || 'Synced details from your Primary Resume!');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Upload a resume first in Resume Builder.');
    } finally {
      setSyncingResume(false);
    }
  };

  const handleUploadDoc = async () => {
    if (!docFile) {
      setError('Select a marksheet or Govt ID file first.');
      return;
    }
    setUploadingDoc(true);
    setError('');
    try {
      const { data } = await agentAPI.uploadDocument(docType, docLabel.trim() || DOC_TYPE_LABELS[docType], docFile);
      setDocuments(data.documents || []);
      setDocFile(null);
      setDocLabel('');
      setSuccess('Document uploaded safely to your Job Profile Vault.');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Document upload failed.');
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleDeleteDoc = async (id: string) => {
    try {
      const { data } = await agentAPI.deleteDocument(id);
      setDocuments(data.documents || []);
    } catch {
      setError('Failed to delete document.');
    }
  };

  const handleViewDoc = async (doc: VaultDoc) => {
    try {
      const rel = doc.file_url.startsWith('/api/v1/') ? doc.file_url.slice('/api/v1'.length) : doc.file_url;
      const resp = await api.get(rel, { responseType: 'blob' });
      const blobUrl = URL.createObjectURL(resp.data);
      window.open(blobUrl, '_blank', 'noopener,noreferrer');
    } catch {
      setError('Could not preview document.');
    }
  };

  const handleConnectImap = async () => {
    if (!email.trim() || !appPassword.trim()) {
      setError('Enter your email and App Password.');
      return;
    }
    setConnecting(true);
    setError('');
    try {
      const cleanPw = appPassword.replace(/\s+/g, '');
      const { data } = await agentAPI.connectEmail(email.trim(), cleanPw, mailProvider);
      setMailConnected(true);
      setSuccess(data.message || 'Mailbox connected!');
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Mailbox connection failed.');
    } finally {
      setConnecting(false);
    }
  };

  const handleScanInbox = async () => {
    setScanning(true);
    setError('');
    try {
      const { data } = await agentAPI.scanInbox(sinceDays, 40);
      setScannedJobs(data.jobs || []);
      setSuccess(`Scanned ${data.total_scanned} emails — found ${data.job_emails_found} job opportunities.`);
      loadPendingJobs();
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Inbox scan failed. Make sure your mailbox is connected.');
    } finally {
      setScanning(false);
    }
  };

  const handleJobAction = async (jobId: string, action: 'approve' | 'dry_run' | 'mark_applied' | 'reject') => {
    setApplyingId(jobId);
    setError('');
    try {
      if (action === 'dry_run') {
        await syncChromeSessions(false);
        const { data } = await agentAPI.previewFillJob(jobId);
        setDryRunResult(prev => ({ ...prev, [jobId]: data }));
        if (data.success) setSuccess(data.message || 'Form preview complete.');
        else {
          setError(data.message || data.error || 'Could not preview form.');
          if (data.status === 'login_required') {
            setPendingResumeJob({ jobId, action: 'dry_run' });
            loadBrowserStatus();
          }
        }
      } else if (action === 'approve') {
        await syncChromeSessions(false);
        const { data } = await agentAPI.approveJob(jobId);
        setDryRunResult(prev => ({ ...prev, [jobId]: data }));
        if (data.success) setSuccess(data.message || 'Submitted form!');
        else {
          setError(data.message || data.error || 'Could not fill form automatically.');
          if (data.status === 'login_required') {
            setPendingResumeJob({ jobId, action: 'approve' });
            loadBrowserStatus();
          }
        }
      } else if (action === 'mark_applied') {
        await agentAPI.markJobApplied(jobId);
        setSuccess('Logged as manually applied.');
      } else {
        await agentAPI.rejectJob(jobId);
      }
      loadPendingJobs();
      loadApplications();
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
          (err.code === 'ECONNABORTED' ? 'Portal took too long to respond (>120s).' : err.message) ||
          'Action failed.'
      );
    } finally {
      setApplyingId(null);
    }
  };

  useEffect(() => {
    if (pendingResumeJob && browserStatus?.portals?.LinkedIn) {
      const target = pendingResumeJob;
      setPendingResumeJob(null);
      setSuccess('Authenticated LinkedIn session detected — resuming your paused job action...');
      handleJobAction(target.jobId, target.action);
    }
  }, [browserStatus?.portals?.LinkedIn]);

  const handleOpenPlatform = (platform: string, customUrl = '') => {
    const fallbackUrls: Record<string, string> = {
      LinkedIn: 'https://www.linkedin.com/login',
      Google: 'https://accounts.google.com/',
      'Microsoft/Workday': 'https://login.microsoftonline.com/',
      Unstop: 'https://unstop.com/login',
      Naukri: 'https://www.naukri.com/nlogin/login',
    };
    const url = customUrl || fallbackUrls[platform] || 'https://www.linkedin.com/';
    if (extConnected && typeof window !== 'undefined') {
      window.postMessage({ source: 'applypilot-web', type: 'EXT_OPEN_PLATFORM', platform, url: customUrl || '' }, '*');
    } else {
      window.open(url, '_blank', 'noopener,noreferrer');
    }
  };

  const handleRefreshPortalStatus = async (portal?: string) => {
    setValidatingPortal(portal || 'all');
    setError('');
    try {
      if (extConnected) {
        window.postMessage({ source: 'applypilot-web', type: 'EXT_DETECT_LOCAL' }, '*');
        await syncChromeSessions(true);
      }
      const { data } = await agentAPI.validateSession(portal);
      setBrowserStatus(data);
      if (portal) {
        const st = data?.portal_details?.[portal]?.status;
        if (st === 'authenticated') setSuccess(`${portal}: Authenticated and available to Job Agent.`);
        else if (st === 'session_expired') setError(`${portal}: Session expired — click Reconnect to refresh in Chrome.`);
        else setError(`${portal}: Not connected — click Open ${portal} to sign in.`);
      } else {
        setSuccess('Refreshed browser and portal session status.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Could not validate session status.');
    } finally {
      setValidatingPortal(null);
    }
  };

  const handleSaveCustomDomain = async () => {
    const clean = customDomainInput.trim().toLowerCase().replace(/^https?:\/\//i, '').split('/')[0];
    if (!clean || !clean.includes('.')) {
      setError('Enter a valid portal domain (e.g. careers.company.com).');
      return;
    }
    setValidatingPortal('Custom');
    setError('');
    try {
      const doms = [clean];
      await agentAPI.saveCustomPortals(doms);
      if (extConnected) {
        window.postMessage({ source: 'applypilot-web', type: 'EXT_SET_CUSTOM_DOMAINS', domains: doms }, '*');
        await syncChromeSessions(true);
      }
      await loadBrowserStatus();
      handleOpenPlatform('Custom', `https://${clean}`);
      setSuccess(`Saved ${clean} and opened portal tab.`);
    } catch {
      setError('Could not save custom portal domain.');
    } finally {
      setValidatingPortal(null);
    }
  };

  const handleDeleteLog = async (id: string) => {
    try {
      await agentAPI.deleteApplication(id);
      setApplications(prev => prev.filter(a => a.id !== id));
      setSuccess('Log deleted.');
    } catch {
      setError('Could not delete log.');
    }
  };

  const handleClearLogs = async (failedOnly: boolean) => {
    try {
      await agentAPI.clearApplications(failedOnly);
      if (failedOnly) {
        setApplications(prev => prev.filter(a => a.status === 'sent'));
        setSuccess('Cleared failed logs.');
      } else {
        setApplications([]);
        setSuccess('Cleared all logs.');
      }
    } catch {
      setError('Could not clear logs.');
    }
  };

  const handleSignOut = () => {
    if (typeof window !== 'undefined') {
      window.postMessage({ source: 'applypilot-web', type: 'EXT_CLEAR_AUTH' }, '*');
    }
    clearTokens();
    router.push('/login');
  };

  const atsBadge = (url?: string) => {
    const u = (url || '').toLowerCase();
    if (u.includes('greenhouse.io')) return { label: 'Greenhouse · No Login', bg: '#DCFCE7', fg: '#15803D' };
    if (u.includes('lever.co')) return { label: 'Lever · No Login', bg: '#DCFCE7', fg: '#15803D' };
    if (u.includes('ashbyhq.com')) return { label: 'Ashby · No Login', bg: '#DCFCE7', fg: '#15803D' };
    if (u.includes('docs.google.com/forms') || u.includes('forms.gle')) return { label: 'Google Form', bg: '#E0F2FE', fg: '#0369A1' };
    if (u.includes('myworkday')) return { label: 'Workday · Session', bg: '#FEF3C7', fg: '#B45309' };
    if (u.includes('unstop.com')) return { label: 'Unstop · Session', bg: '#FFE1EA', fg: '#E51F52' };
    return { label: 'AI HTML/CSS Extractor', bg: '#EDE9FE', fg: '#6D28D9' };
  };

  return (
    <div style={{ minHeight: '100vh' }}>
      {/* Clean Unified Navbar — No Chat / Feed clutter */}
      <nav className="ce-navbar">
        <div className="container" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: '60px', maxWidth: '1040px' }}>
          <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--color-text-primary)', fontWeight: '800', fontSize: '1.1rem' }}>
            <span style={{
              width: '32px', height: '32px', borderRadius: '9px',
              background: 'var(--color-accent-primary)', color: '#fff',
              display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontWeight: '800',
            }}>C</span>
            CampusEra <span style={{ fontSize: '0.78rem', color: 'var(--color-text-muted)', fontWeight: '600' }}>· ApplyPilot</span>
          </Link>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
            <button type="button" onClick={toggleDark} aria-label="Toggle dark mode" className="btn btn-secondary btn-icon">
              {dark ? <SunIcon size={16} /> : <MoonIcon size={16} />}
            </button>
            <Link href="/resume" className="btn btn-secondary btn-sm">Resume</Link>
            {(userRole === 'admin' || userRole === 'moderator') && (
              <Link href="/admin" className="btn btn-secondary btn-sm" style={{ color: 'var(--color-accent-primary)' }}>
                Admin
              </Link>
            )}
            <Link href="/settings" className="btn btn-ghost btn-sm">Account</Link>
            <button onClick={handleSignOut} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)' }}>Sign Out</button>
          </div>
        </div>
      </nav>

      <main style={{ maxWidth: '1040px', margin: '0 auto', padding: '86px 1.25rem 3rem' }}>
        {/* Status Summary Strip */}
        <div className="glass-card" style={{ padding: '0.9rem 1.2rem', marginBottom: '0.9rem', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.65rem', alignItems: 'center' }}>
          <div>
            <div style={{ fontWeight: '800', fontSize: '1.05rem' }}>
              AI Job <span style={{ color: 'var(--color-accent-primary)' }}>Agent</span>
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--color-text-secondary)', marginTop: '0.15rem' }}>
              {selectedMode === 'silent' ? 'Total Automation' : selectedMode === 'smart' ? `Semi Mode (${waitHours}h)` : 'Total Control'}
              {' · '}{mailConnected ? `${settings?.email || 'Mail On'}` : 'No Mailbox'}
              {' · '}{settings?.today_applied ?? 0}/{dailyLimit} today
            </div>
          </div>
          <div style={{ display: 'flex', gap: '0.45rem' }}>
            <button onClick={() => setTab('profile')} className="btn btn-secondary btn-sm">Profile</button>
            <Link href="/resume" className="btn btn-primary btn-sm">Resume</Link>
          </div>
        </div>

        {/* Clean 6-Pillar Tabs */}
        <div style={{ display: 'flex', gap: '0.4rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
          {[
            { key: 'modes', label: 'Modes' },
            { key: 'profile', label: `Profile (${documents.length})` },
            { key: 'mailbox', label: `Mail ${mailConnected ? '✓' : ''}` },
            { key: 'setup', label: 'Sessions' },
            { key: 'pending', label: `Jobs (${pendingJobs.length})` },
            { key: 'history', label: `Log (${applications.length})` },
          ].map(t => (
            <button
              key={t.key}
              onClick={() => setTab(t.key as AgentTab)}
              className="btn btn-sm"
              style={{
                background: tab === t.key ? 'var(--color-accent-primary)' : 'var(--color-bg-card)',
                border: tab === t.key ? 'none' : '1px solid var(--glass-border)',
                color: tab === t.key ? '#FFFFFF' : 'var(--color-text-secondary)',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {error && (
          <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: 'rgba(220,38,38,0.08)', border: '1px solid rgba(220,38,38,0.25)', color: 'var(--color-accent-red)', marginBottom: '1rem', fontSize: '0.85rem' }}>
            ❌ {error}
            <button onClick={() => setError('')} style={{ float: 'right', background: 'none', border: 'none', color: 'inherit', cursor: 'pointer' }}>✕</button>
          </div>
        )}
        {success && (
          <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: '#ECFDF5', border: '1px solid #A7F3D0', color: '#047857', marginBottom: '1rem', fontSize: '0.85rem' }}>
            ✅ {success}
            <button onClick={() => setSuccess('')} style={{ float: 'right', background: 'none', border: 'none', color: 'inherit', cursor: 'pointer' }}>✕</button>
          </div>
        )}

        {/* TAB 1: 3 MODES + DIRECT URL FORM FILLER (Clean Minimal Cards + InfoTips + SVG Icons) */}
        {tab === 'modes' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.1rem' }}>
            <div className="glass-card" style={{ padding: '1.4rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.9rem' }}>
                <h2 style={{ fontSize: '1.1rem', fontWeight: '800' }}>Agent Mode</h2>
                <InfoTip text="Applies strictly by filling job forms — never sends cold emails to no-reply inboxes." />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.8rem', marginBottom: '1rem' }}>
                {[
                  { id: 'silent', title: 'Total Automation', badge: 'Mode 1', icon: <AutoBoltIcon size={18} />, bg: '#DCFCE7', fg: '#15803D', info: 'Automatically fills & submits matched job forms right after inbox scanning.' },
                  { id: 'smart', title: 'Semi Mode', badge: 'Mode 2', icon: <SemiSlidersIcon size={18} />, bg: '#FEF3C7', fg: '#B45309', info: `Waits ${waitHours}h for your review — auto-fills cleanly if you do not respond.` },
                  { id: 'manual', title: 'Total Control', badge: 'Mode 3', icon: <ControlShieldIcon size={18} />, bg: '#E0F2FE', fg: '#0369A1', info: 'Never submits on its own. Prepares Dry Run previews until you click Apply.' },
                ].map(m => {
                  const active = selectedMode === m.id;
                  return (
                    <div
                      key={m.id}
                      onClick={() => handleSaveModeSettings(m.id as any)}
                      style={{
                        cursor: 'pointer', padding: '1rem', borderRadius: 'var(--radius-md)',
                        border: active ? '2px solid var(--color-accent-primary)' : '1px solid var(--glass-border)',
                        background: active ? 'var(--color-live-soft)' : 'var(--color-surface-subtle)',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.55rem' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}>
                          <span style={{ width: '32px', height: '32px', borderRadius: '10px', background: m.bg, color: m.fg, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
                            {m.icon}
                          </span>
                          <span className="badge badge-blue" style={{ fontSize: '0.64rem' }}>{m.badge}</span>
                        </div>
                        <InfoTip text={m.info} />
                      </div>
                      <div style={{ fontWeight: '800', fontSize: '0.96rem' }}>{m.title}</div>
                    </div>
                  );
                })}
              </div>

              <div style={{ display: 'flex', gap: '0.85rem', flexWrap: 'wrap', alignItems: 'flex-end' }}>
                {selectedMode === 'smart' && (
                  <div>
                    <label className="input-label">Wait (hrs)</label>
                    <input type="number" min={1} max={72} className="input" style={{ width: '105px' }} value={waitHours} onChange={e => setWaitHours(Number(e.target.value) || 4)} />
                  </div>
                )}
                <div>
                  <label className="input-label">Daily Cap</label>
                  <input type="number" min={1} max={50} className="input" style={{ width: '105px' }} value={dailyLimit} onChange={e => setDailyLimit(Number(e.target.value) || 10)} />
                </div>
                <button onClick={() => handleSaveModeSettings()} disabled={savingMode} className="btn btn-primary btn-sm">
                  {savingMode ? 'Saving...' : 'Save'}
                </button>
                <button onClick={handleRunAutoNow} disabled={runningAuto || selectedMode === 'manual'} className="btn btn-secondary btn-sm">
                  {runningAuto ? 'Running...' : 'Run Queue'}
                </button>
              </div>
            </div>

            {/* Direct Job Form URL Filler */}
            <div className="glass-card" style={{ padding: '1.4rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.9rem' }}>
                <span style={{ width: '32px', height: '32px', borderRadius: '10px', background: '#FFEDD5', color: '#F97316', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
                  <TargetFormIcon size={18} />
                </span>
                <h3 style={{ fontSize: '1.05rem', fontWeight: '800' }}>Direct Form Fill</h3>
                <InfoTip text="Paste any Greenhouse, Lever, Workday, Google Forms, or company career link — the AI HTML/CSS Extractor maps and fills fields using your Profile." />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.7rem', marginBottom: '0.8rem' }}>
                <div style={{ gridColumn: '1 / -1' }}>
                  <input className="input" placeholder="Paste job form URL (Greenhouse, Lever, Workday, or company link)" value={directUrl} onChange={e => setDirectUrl(e.target.value)} />
                </div>
                <input className="input" placeholder="Company (optional)" value={directCompany} onChange={e => setDirectCompany(e.target.value)} />
                <input className="input" placeholder="Role (optional)" value={directTitle} onChange={e => setDirectTitle(e.target.value)} />
              </div>

              <div style={{ display: 'flex', gap: '0.55rem', flexWrap: 'wrap' }}>
                <button onClick={() => handleDirectUrlRun(true)} disabled={directRunning} className="btn btn-secondary btn-sm">
                  {directRunning ? 'Extracting...' : 'Dry Run'}
                </button>
                <button onClick={() => handleDirectUrlRun(false)} disabled={directRunning} className="btn btn-primary btn-sm">
                  {directRunning ? 'Submitting...' : 'Auto-Fill & Submit'}
                </button>
              </div>

              {directRunning && liveProgress && (
                <div style={{ marginTop: '0.75rem', padding: '0.65rem 0.9rem', borderRadius: '8px', background: '#EFF6FF', border: '1px solid #BFDBFE', fontSize: '0.8rem', color: '#1E40AF' }}>
                  <strong>[{liveProgress.stage || 'Running'}]</strong> {liveProgress.step} {liveProgress.detail ? `— ${liveProgress.detail}` : ''}
                </div>
              )}

              {directResult && (
                <div style={{ marginTop: '1rem', padding: '1rem', borderRadius: 'var(--radius-md)', background: 'var(--color-surface-subtle)', border: '1px solid var(--glass-border)', fontSize: '0.82rem' }}>
                  <div><strong>Engine Used:</strong> {directResult.engine} · <strong>Status:</strong> {directResult.status} · <strong>Fields Filled:</strong> {directResult.fields_filled ?? 0}</div>
                  {directResult.filled_fields?.length > 0 && (
                    <div style={{ marginTop: '0.35rem', color: '#15803D' }}>Filled: {directResult.filled_fields.join(', ')}</div>
                  )}
                  {directResult.extracted_form_schema?.length > 0 && (
                    <div style={{ marginTop: '0.65rem' }}>
                      <strong>Extracted HTML/CSS Form Selectors ({directResult.extracted_form_schema.length}):</strong>
                      <div style={{ maxHeight: '170px', overflowY: 'auto', marginTop: '0.35rem', background: 'var(--color-bg-card)', padding: '0.5rem', borderRadius: '8px', border: '1px solid var(--glass-border)' }}>
                        {directResult.extracted_form_schema.map((f: any, idx: number) => (
                          <div key={idx} style={{ padding: '2px 0', borderBottom: '1px solid #F3F4F6' }}>
                            <code>{f.css_selector}</code> ({f.tag}/{f.type || 'text'}) → <strong>{f.mapped_profile_key}</strong> {f.label ? `· "${f.label}"` : ''}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: COMPLETE JOB PROFILE & DOCUMENT VAULT (B) */}
        {tab === 'profile' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="glass-card" style={{ padding: '1.5rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
                <div>
                  <h2 style={{ fontSize: '1.15rem', fontWeight: '800' }}>Complete Job Profile</h2>
                  <p style={{ fontSize: '0.82rem', color: 'var(--color-text-secondary)' }}>
                    Used automatically by both the AI Form Agent and the ATS Resume Builder.
                  </p>
                </div>
                <button onClick={handleSyncFromResume} disabled={syncingResume} className="btn btn-secondary btn-sm">
                  {syncingResume ? '⏳ Syncing...' : '✨ Auto-Fill from Primary Resume'}
                </button>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.85rem' }}>
                {[
                  { key: 'first_name', label: 'First Name', ph: 'Gautam' },
                  { key: 'last_name', label: 'Last Name', ph: 'Chand' },
                  { key: 'phone', label: 'Phone / WhatsApp', ph: '+91 9876543210' },
                  { key: 'dob', label: 'Date of Birth', ph: 'YYYY-MM-DD' },
                  { key: 'university', label: 'University / College', ph: 'Graphic Era Hill University' },
                  { key: 'degree', label: 'Degree', ph: 'B.Tech' },
                  { key: 'major', label: 'Branch / Major', ph: 'Computer Science' },
                  { key: 'graduation_year', label: 'Graduation Year', ph: '2027' },
                  { key: 'cgpa', label: 'CGPA / College %', ph: '8.5' },
                  { key: 'tenth_percentage', label: '10th Marks (%)', ph: '92.4' },
                  { key: 'twelfth_percentage', label: '12th Marks (%)', ph: '89.0' },
                  { key: 'linkedin', label: 'LinkedIn URL', ph: 'https://linkedin.com/in/...' },
                  { key: 'github', label: 'GitHub URL', ph: 'https://github.com/...' },
                  { key: 'website', label: 'Portfolio Website', ph: 'https://...' },
                  { key: 'city', label: 'City', ph: 'Dehradun' },
                  { key: 'state', label: 'State', ph: 'Uttarakhand' },
                  { key: 'postal_code', label: 'PIN / Postal Code', ph: '248001' },
                  { key: 'country', label: 'Country', ph: 'India' },
                  { key: 'current_title', label: 'Target / Current Role', ph: 'Software Engineer Intern' },
                  { key: 'notice_period', label: 'Notice Period / Availability', ph: 'Immediate' },
                ].map(field => (
                  <div key={field.key}>
                    <label className="input-label">{field.label}</label>
                    <input
                      className="input"
                      placeholder={field.ph}
                      value={profile[field.key] || ''}
                      onChange={e => setProfile(prev => ({ ...prev, [field.key]: e.target.value }))}
                    />
                  </div>
                ))}

                <div>
                  <label className="input-label">Govt ID Type</label>
                  <select className="input" value={profile.govt_id_type || ''} onChange={e => setProfile(prev => ({ ...prev, govt_id_type: e.target.value }))}>
                    <option value="">Select ID Type</option>
                    <option value="Aadhaar">Aadhaar Card</option>
                    <option value="PAN">PAN Card</option>
                    <option value="Passport">Passport</option>
                    <option value="College ID">College / University ID</option>
                  </select>
                </div>

                <div>
                  <label className="input-label">
                    Govt ID Number {profile.govt_id_masked ? `(Saved: ${profile.govt_id_masked})` : '(Encrypted)'}
                  </label>
                  <input
                    className="input"
                    type="password"
                    placeholder={profile.govt_id_masked || 'Enter ID number to store encrypted'}
                    value={govtIdNumberInput}
                    onChange={e => setGovtIdNumberInput(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ marginTop: '0.85rem' }}>
                <label className="input-label">Skills (comma-separated)</label>
                <input
                  className="input"
                  placeholder="Python, React, FastAPI, SQL, Docker"
                  value={Array.isArray(profile.skills) ? profile.skills.join(', ') : (profile.skills || '')}
                  onChange={e => setProfile(prev => ({ ...prev, skills: e.target.value.split(',').map(s => s.trim()).filter(Boolean) }))}
                />
              </div>

              <div style={{ marginTop: '0.85rem' }}>
                <label className="input-label">Professional Summary / Bio</label>
                <textarea className="input" rows={3} placeholder="Short summary for cover letters and ATS resume..." value={profile.summary || ''} onChange={e => setProfile(prev => ({ ...prev, summary: e.target.value }))} />
              </div>

              <div style={{ marginTop: '1rem' }}>
                <button onClick={handleSaveProfile} disabled={savingProfile} className="btn btn-primary btn-sm">
                  {savingProfile ? 'Saving Profile...' : '💾 Save Job Profile'}
                </button>
              </div>
            </div>

            {/* Document Vault (Marksheets & Govt ID files) */}
            <div className="glass-card" style={{ padding: '1.5rem' }}>
              <h3 style={{ fontSize: '1.08rem', fontWeight: '800', marginBottom: '0.25rem' }}>🗂️ Marksheets &amp; Govt ID Document Vault</h3>
              <p style={{ fontSize: '0.82rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
                Keep your 10th/12th marksheets, semester transcripts, and Govt ID stored privately per user alongside your resumes.
              </p>

              <div style={{ display: 'flex', gap: '0.65rem', flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: '1rem' }}>
                <div>
                  <label className="input-label">Document Type</label>
                  <select className="input" value={docType} onChange={e => setDocType(e.target.value)}>
                    {Object.entries(DOC_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </div>
                <div style={{ flex: 1, minWidth: '180px' }}>
                  <label className="input-label">Label (optional)</label>
                  <input className="input" placeholder="e.g. CBSE Class 12 Marksheet" value={docLabel} onChange={e => setDocLabel(e.target.value)} />
                </div>
                <div>
                  <input ref={docFileRef} type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.docx" style={{ display: 'none' }} onChange={e => { if (e.target.files?.[0]) setDocFile(e.target.files[0]); }} />
                  <button type="button" onClick={() => docFileRef.current?.click()} className="btn btn-secondary btn-sm">
                    {docFile ? `📎 ${docFile.name.slice(0, 22)}` : 'Select File'}
                  </button>
                </div>
                <button type="button" onClick={handleUploadDoc} disabled={!docFile || uploadingDoc} className="btn btn-primary btn-sm">
                  {uploadingDoc ? 'Uploading...' : '+ Upload Document'}
                </button>
              </div>

              {documents.length === 0 ? (
                <div style={{ padding: '1.25rem', textAlign: 'center', background: 'var(--color-surface-subtle)', borderRadius: 'var(--radius-md)', fontSize: '0.84rem', color: 'var(--color-text-muted)' }}>
                  No marksheets or IDs uploaded yet.
                </div>
              ) : (
                <div style={{ display: 'grid', gap: '0.5rem' }}>
                  {documents.map(d => (
                    <div key={d.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.65rem 0.9rem', background: 'var(--color-surface-subtle)', borderRadius: 'var(--radius-sm)', border: '1px solid var(--glass-border)' }}>
                      <div>
                        <span className="badge badge-blue" style={{ fontSize: '0.65rem', marginRight: '0.5rem' }}>{DOC_TYPE_LABELS[d.doc_type] || d.doc_type}</span>
                        <strong style={{ fontSize: '0.88rem' }}>{d.label}</strong>
                        <span style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginLeft: '0.5rem' }}>{d.filename}</span>
                      </div>
                      <div style={{ display: 'flex', gap: '0.4rem' }}>
                        <button onClick={() => handleViewDoc(d)} className="btn btn-secondary btn-sm" style={{ padding: '0.25rem 0.6rem', fontSize: '0.75rem' }}>View</button>
                        <button onClick={() => handleDeleteDoc(d.id)} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)', padding: '0.25rem 0.5rem' }}>🗑</button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 3: MAILBOX CONNECTION (GOOGLE & MICROSOFT MAIL) */}
        {tab === 'mailbox' && (
          <div className="glass-card" style={{ padding: '1.5rem' }}>
            <h2 style={{ fontSize: '1.15rem', fontWeight: '800', marginBottom: '0.25rem' }}>Placement Mailbox (Read-Only Scan)</h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
              The agent reads job &amp; placement emails from your Google Mail or Microsoft Outlook inbox to extract application links — it never sends outgoing emails.
            </p>

            {/* Connected State Shown First! */}
            {mailConnected && (
              <div style={{
                padding: '1.15rem', borderRadius: 'var(--radius-md)',
                background: '#ECFDF5', border: '1px solid #A7F3D0', marginBottom: '1.25rem',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
                  <div>
                    <span className="badge badge-green" style={{ marginRight: '0.5rem' }}>
                      ✓ Connected ({settings?.provider === 'gmail_oauth' ? 'Google Mail OAuth' : settings?.provider === 'outlook_oauth' ? 'Microsoft Mail OAuth' : 'IMAP App Password'})
                    </span>
                    <strong style={{ fontSize: '0.95rem', color: '#065F46' }}>{settings?.email}</strong>
                  </div>
                  <button onClick={() => agentAPI.disconnect().then(() => { setMailConnected(false); loadSettings(); })} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)' }}>
                    Disconnect Mail
                  </button>
                </div>
                <p style={{ fontSize: '0.78rem', color: '#047857', marginBottom: '0.8rem' }}>
                  Your mailbox is already linked — no App Password is needed! Click Scan Inbox anytime to fetch recent placement &amp; job links.
                </p>
                <div style={{ display: 'flex', gap: '0.65rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <select className="input" style={{ width: '140px' }} value={sinceDays} onChange={e => setSinceDays(Number(e.target.value))}>
                    <option value={3}>Last 3 days</option>
                    <option value={7}>Last 7 days</option>
                    <option value={14}>Last 14 days</option>
                    <option value={30}>Last 30 days</option>
                  </select>
                  <button onClick={handleScanInbox} disabled={scanning} className="btn btn-primary btn-sm">
                    {scanning ? '⏳ Scanning Inbox...' : '🔍 Scan Inbox for Job Links'}
                  </button>
                  <button onClick={() => setTab('pending')} className="btn btn-secondary btn-sm">
                    View Scanned Jobs ({pendingJobs.length}) →
                  </button>
                </div>
              </div>
            )}

            {/* If not connected, show direct connect options; if connected, keep switch-account inside collapsible details */}
            <details open={!mailConnected} style={{ borderTop: mailConnected ? '1px solid var(--glass-border)' : 'none', paddingTop: mailConnected ? '1rem' : 0 }}>
              <summary style={{ cursor: 'pointer', fontWeight: '700', fontSize: '0.9rem', color: 'var(--color-text-secondary)', marginBottom: '0.75rem' }}>
                {mailConnected ? 'Switch Mailbox or Connect Another Account (Optional)' : 'Choose How to Connect Your Inbox'}
              </summary>

              {/* Quick OAuth Connect */}
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1.15rem' }}>
                <button
                  type="button"
                  onClick={() => {
                    window.location.href = authAPI.oauthStartUrl('google', '/agent?tab=pending');
                  }}
                  className="btn btn-secondary btn-sm"
                >
                  🔵 Connect Google Mail (1-Click OAuth)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    window.location.href = authAPI.oauthStartUrl('microsoft', '/agent?tab=pending');
                  }}
                  className="btn btn-secondary btn-sm"
                >
                  🟦 Connect Microsoft Mail (1-Click OAuth)
                </button>
              </div>

              <div style={{ borderTop: '1px solid var(--glass-border)', paddingTop: '1rem' }}>
                <div style={{ fontWeight: '700', fontSize: '0.9rem', marginBottom: '0.35rem' }}>Or Connect via IMAP 16-Character App Password</div>
                <p style={{ fontSize: '0.76rem', color: 'var(--color-text-muted)', marginBottom: '0.65rem' }}>
                  Note: Regular Gmail/Outlook passwords do not work for IMAP — generate an App Password in Google Account → Security → App passwords.
                </p>
                <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
                  {(['gmail', 'outlook'] as const).map(p => (
                    <button key={p} type="button" onClick={() => setMailProvider(p)} className="btn btn-sm"
                      style={{
                        background: mailProvider === p ? 'var(--color-accent-primary)' : 'var(--color-surface-subtle)',
                        color: mailProvider === p ? '#fff' : 'var(--color-text-secondary)',
                        border: '1px solid var(--glass-border)',
                      }}>
                      {p === 'gmail' ? 'Gmail (imap.gmail.com)' : 'Microsoft Outlook (outlook.office365.com)'}
                    </button>
                  ))}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.75rem', marginBottom: '0.75rem' }}>
                  <div>
                    <label className="input-label">IMAP Email Address</label>
                    <input name="imap_email" autoComplete="off" className="input" type="email" placeholder={mailProvider === 'gmail' ? 'you@gmail.com' : 'you@outlook.com'} value={email} onChange={e => setEmail(e.target.value)} />
                  </div>
                  <div>
                    <label className="input-label">16-Character App Password</label>
                    <div style={{ display: 'flex', gap: '0.35rem' }}>
                      <input name="imap_app_pw" autoComplete="new-password" className="input" type={showAppPassword ? 'text' : 'password'} placeholder="xxxx xxxx xxxx xxxx" value={appPassword} onChange={e => setAppPassword(e.target.value)} />
                      <button type="button" onClick={() => setShowAppPassword(v => !v)} className="btn btn-secondary btn-sm">{showAppPassword ? 'Hide' : 'Show'}</button>
                    </div>
                  </div>
                </div>
                <button onClick={handleConnectImap} disabled={connecting} className="btn btn-primary btn-sm">
                  {connecting ? 'Connecting...' : '🔗 Save & Connect IMAP Mailbox'}
                </button>
              </div>
            </details>
          </div>
        )}

        {/* TAB 4: PORTAL SESSIONS (EXISTING-SESSION-FIRST REUSE BRIDGE) */}
        {tab === 'setup' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
            <div className="glass-card" style={{ padding: '1.3rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', marginBottom: '0.75rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                  <h2 style={{ fontSize: '1.1rem', fontWeight: '800' }}>Portal Sessions</h2>
                  <InfoTip text="Reuses your existing authenticated Chrome sessions automatically — zero credential re-entry. Public ATS portals (Greenhouse, Lever, Ashby) always work with no login." />
                </div>
                <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', flexWrap: 'wrap' }}>
                  <span className={extConnected ? 'badge badge-green' : 'badge badge-amber'}>
                    {extConnected ? `Browser Connected · v${extVersion || '2.0.0'}` : 'Browser Disconnected'}
                  </span>
                  <span className="badge badge-green">Public ATS Ready</span>
                  <button
                    type="button"
                    onClick={() => handleRefreshPortalStatus()}
                    disabled={validatingPortal !== null}
                    className="btn btn-secondary btn-sm"
                  >
                    {validatingPortal === 'all' ? 'Refreshing...' : '↻ Refresh Status'}
                  </button>
                </div>
              </div>

              {!extConnected ? (
                <div style={{ padding: '0.85rem 1rem', borderRadius: 'var(--radius-md)', border: '1px solid var(--glass-border)', background: 'var(--color-surface-subtle)', marginBottom: '1rem' }}>
                  <div style={{ fontWeight: '700', fontSize: '0.88rem', marginBottom: '0.35rem' }}>
                    Connect Your Chrome Browser (One-Time Setup)
                  </div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--color-text-secondary)', lineHeight: 1.5, marginBottom: '0.65rem' }}>
                    Install the lightweight Chrome Session Bridge so the Job Agent automatically reuses your logged-in Chrome sessions (LinkedIn, Google, Microsoft/Workday, Unstop, Naukri) without asking for passwords:
                    <br />1. Download &amp; unzip <strong>ApplyPilot Session Bridge</strong> → 2. Open <code>chrome://extensions</code> &amp; enable Developer mode → 3. Click <strong>Load unpacked</strong> → select the folder.
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                    <a href="/applypilot-session-sync.zip" download className="btn btn-primary btn-sm">
                      ⬇ Download Chrome Bridge (.zip)
                    </a>
                    <button
                      type="button"
                      onClick={() => {
                        const token = localStorage.getItem('ht_access_token') || '';
                        let userId = '';
                        try { userId = JSON.parse(localStorage.getItem('ht_user') || '{}').id || ''; } catch {}
                        window.postMessage({ source: 'applypilot-web', type: 'EXT_PING', token, userId, apiUrl: getApiUrl() }, '*');
                        handleRefreshPortalStatus();
                      }}
                      className="btn btn-secondary btn-sm"
                    >
                      Check Connection
                    </button>
                  </div>
                </div>
              ) : (
                <div style={{ fontSize: '0.8rem', color: 'var(--color-text-secondary)', marginBottom: '0.9rem' }}>
                  Chrome Session Bridge is active — authenticated tabs are automatically synced and validated per user.
                </div>
              )}

              {/* Platform Status Cards */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(270px, 1fr))', gap: '0.75rem' }}>
                {([
                  { key: 'LinkedIn', label: 'LinkedIn', openLabel: 'Open LinkedIn' },
                  { key: 'Google', label: 'Google', openLabel: 'Open Google' },
                  { key: 'Microsoft/Workday', label: 'Microsoft / Workday', openLabel: 'Open Microsoft' },
                  { key: 'Unstop', label: 'Unstop', openLabel: 'Open Unstop' },
                  { key: 'Naukri', label: 'Naukri', openLabel: 'Open Naukri' },
                ] as const).map(({ key, label, openLabel }) => {
                  const backendDetail = browserStatus?.portal_details?.[key];
                  const localDetail = localPlatforms[key];
                  const rawStatus = backendDetail?.status || (browserStatus?.portals?.[key] ? 'authenticated' : (extConnected ? (localDetail?.status || 'not_connected') : 'browser_disconnected'));
                  const available = Boolean(backendDetail?.session_available ?? browserStatus?.portals?.[key]);
                  const lastVal = backendDetail?.last_validated_at ? new Date(backendDetail.last_validated_at).toLocaleString() : 'Not yet validated';

                  const statusMap: Record<string, { text: string; badgeClass: string }> = {
                    authenticated: { text: 'Authenticated', badgeClass: 'badge badge-green' },
                    session_expired: { text: 'Session Expired', badgeClass: 'badge badge-red' },
                    authentication_required: { text: 'Authentication Required', badgeClass: 'badge badge-amber' },
                    authentication_failed: { text: 'Authentication Failed', badgeClass: 'badge badge-red' },
                    browser_disconnected: { text: 'Browser Disconnected', badgeClass: 'badge badge-amber' },
                    not_connected: { text: 'Not Connected', badgeClass: 'badge' },
                  };
                  const stUi = statusMap[rawStatus] || statusMap.not_connected;
                  const needsReconnect = rawStatus === 'session_expired' || rawStatus === 'authentication_required' || rawStatus === 'authentication_failed' || rawStatus === 'not_connected';

                  return (
                    <div key={key} style={{ padding: '0.95rem', borderRadius: 'var(--radius-md)', border: '1px solid var(--glass-border)', background: 'var(--color-surface-subtle)', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem' }}>
                        <span style={{ fontWeight: '800', fontSize: '0.95rem' }}>{label}</span>
                        <span className={stUi.badgeClass}>{stUi.text}</span>
                      </div>
                      <div style={{ fontSize: '0.78rem', color: available ? '#15803D' : 'var(--color-text-secondary)', fontWeight: 600 }}>
                        Session: {available ? 'Available to Job Agent' : 'Not available — sign in in Chrome'}
                      </div>
                      <div style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)' }}>
                        Last validated: {lastVal}
                      </div>
                      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.2rem' }}>
                        <button type="button" onClick={() => handleOpenPlatform(key)} className="btn btn-secondary btn-sm">
                          {openLabel}
                        </button>
                        {needsReconnect && (
                          <button type="button" onClick={() => handleOpenPlatform(key)} className="btn btn-primary btn-sm">
                            Reconnect
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleRefreshPortalStatus(key)}
                          disabled={validatingPortal === key}
                          className="btn btn-ghost btn-sm"
                        >
                          {validatingPortal === key ? 'Checking...' : 'Refresh Status'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Custom URL / College Placement Portal */}
              <div style={{ marginTop: '1rem', paddingTop: '0.9rem', borderTop: '1px solid var(--glass-border)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.45rem', flexWrap: 'wrap', gap: '0.4rem' }}>
                  <span style={{ fontWeight: '700', fontSize: '0.88rem' }}>Custom Portal URL</span>
                  {browserStatus?.portal_details?.Custom && (
                    <span className={browserStatus.portal_details.Custom.session_available ? 'badge badge-green' : 'badge'}>
                      {browserStatus.portal_details.Custom.session_available ? 'Authenticated · Available to Job Agent' : 'Not Connected'}
                    </span>
                  )}
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <input
                    className="input"
                    style={{ flex: 1, minWidth: '220px' }}
                    placeholder="careers.company.com or placement-portal.edu"
                    value={customDomainInput}
                    onChange={e => setCustomDomainInput(e.target.value)}
                  />
                  <button type="button" onClick={handleSaveCustomDomain} disabled={validatingPortal === 'Custom'} className="btn btn-secondary btn-sm">
                    Open Custom Portal
                  </button>
                  <button type="button" onClick={() => handleRefreshPortalStatus('Custom')} disabled={validatingPortal === 'Custom'} className="btn btn-ghost btn-sm">
                    Refresh Status
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 5: SCANNED & PENDING JOBS */}
        {tab === 'pending' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {pendingJobs.length === 0 && scannedJobs.length === 0 ? (
              <div className="glass-card" style={{ padding: '2.5rem', textAlign: 'center' }}>
                <div style={{ fontSize: '2.5rem', marginBottom: '0.5rem' }}>📬</div>
                <h3 style={{ fontWeight: '800', marginBottom: '0.35rem' }}>No pending inbox jobs right now</h3>
                <p style={{ fontSize: '0.85rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
                  Connect your Google or Microsoft mailbox to scan job links, or paste any job URL directly in &quot;Modes &amp; Form URL&quot;.
                </p>
                <button onClick={() => setTab('mailbox')} className="btn btn-primary btn-sm">Connect &amp; Scan Mailbox</button>
              </div>
            ) : (
              pendingJobs.map(job => {
                const badge = atsBadge(job.apply_link);
                const dr = dryRunResult[job.id];
                return (
                  <div key={job.id} className="glass-card" style={{ padding: '1.25rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.5rem' }}>
                      <div>
                        <div style={{ fontWeight: '800', fontSize: '1rem' }}>{job.job_title || job.email_subject}</div>
                        <div style={{ fontSize: '0.82rem', color: 'var(--color-text-secondary)' }}>
                          {job.company || 'Company'} {job.location ? `· ${job.location}` : ''} {job.deadline ? `· Deadline: ${job.deadline}` : ''}
                        </div>
                      </div>
                      <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', flexWrap: 'wrap' }}>
                        {job.status === 'needs_session' && (
                          <span className="badge badge-red" style={{ fontSize: '0.68rem' }}>🔐 Needs Session Cookies</span>
                        )}
                        {job.status === 'failed' && (
                          <span className="badge badge-red" style={{ fontSize: '0.68rem' }}>⚠️ Failed · Ready to Retry</span>
                        )}
                        <span style={{ fontSize: '0.7rem', fontWeight: '700', padding: '3px 9px', borderRadius: '99px', background: badge.bg, color: badge.fg }}>
                          {badge.label}
                        </span>
                        <span className="badge badge-blue">{Math.round((job.match_score || 0) * 100)}% Match</span>
                      </div>
                    </div>

                    {job.apply_link && (
                      <div style={{ fontSize: '0.76rem', color: 'var(--color-accent-blue)', marginBottom: '0.6rem', wordBreak: 'break-all' }}>
                        🔗 <a href={job.apply_link} target="_blank" rel="noreferrer">{job.apply_link}</a>
                      </div>
                    )}

                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <button onClick={() => handleJobAction(job.id, 'dry_run')} disabled={applyingId === job.id || !job.apply_link} className="btn btn-secondary btn-sm">
                        🔍 Dry Run Form
                      </button>
                      <button onClick={() => handleJobAction(job.id, 'approve')} disabled={applyingId === job.id || !job.apply_link} className="btn btn-primary btn-sm">
                        {applyingId === job.id ? '⏳ Filling...' : (job.status === 'failed' || job.status === 'needs_session' ? '↻ Retry Auto-Fill' : '🚀 Auto-Fill & Submit')}
                      </button>
                      <button onClick={() => handleJobAction(job.id, 'mark_applied')} disabled={applyingId === job.id} className="btn btn-secondary btn-sm">
                        ✓ Mark Applied
                      </button>
                      <button onClick={() => handleJobAction(job.id, 'reject')} disabled={applyingId === job.id} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)' }}>
                        Skip
                      </button>
                    </div>

                    {applyingId === job.id && liveProgress && (
                      <div style={{ marginTop: '0.65rem', padding: '0.6rem 0.85rem', background: '#EFF6FF', border: '1px solid #BFDBFE', borderRadius: '8px', fontSize: '0.78rem', color: '#1E40AF' }}>
                        <strong>[{liveProgress.stage || 'Running'}]</strong> {liveProgress.step} {liveProgress.detail ? `— ${liveProgress.detail}` : ''}
                      </div>
                    )}

                    {dr && (
                      <div style={{ marginTop: '0.65rem', padding: '0.65rem', background: 'var(--color-surface-subtle)', borderRadius: '8px', fontSize: '0.78rem' }}>
                        Engine: <strong>{dr.engine}</strong> · Status: <strong>{dr.status}</strong> · Fields filled: <strong>{dr.fields_filled ?? 0}</strong>
                        {(dr.message || dr.error) && <div style={{ marginTop: '0.3rem', color: 'var(--color-text-secondary)' }}>{dr.message || dr.error}</div>}
                        {dr.status === 'login_required' && (
                          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.45rem' }}>
                            {String(job.apply_link || '').toLowerCase().includes('linkedin.com') && (
                              <button onClick={() => { setPendingResumeJob({ jobId: job.id, action: 'dry_run' }); handleOpenPlatform('LinkedIn'); }} className="btn btn-primary btn-sm" style={{ padding: '2px 8px', fontSize: '0.72rem' }}>
                                Open LinkedIn &amp; Auto-Resume
                              </button>
                            )}
                            <button onClick={() => setTab('setup')} className="btn btn-secondary btn-sm" style={{ padding: '2px 8px', fontSize: '0.72rem' }}>
                              Check Sessions Tab →
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* TAB 6: JOB LOG (WITH STORAGE DELETE) */}
        {tab === 'history' && (
          <div className="glass-card" style={{ padding: '1.4rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.65rem', marginBottom: '1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
                <h2 style={{ fontSize: '1.1rem', fontWeight: '800' }}>Job Log</h2>
                <InfoTip text="Audit history of every attempted or submitted application. Delete old or failed logs anytime to save database storage." />
              </div>
              {applications.length > 0 && (
                <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap' }}>
                  <button type="button" onClick={() => handleClearLogs(true)} className="btn btn-secondary btn-sm">
                    Clear Failed
                  </button>
                  <button type="button" onClick={() => handleClearLogs(false)} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)' }}>
                    Clear All
                  </button>
                </div>
              )}
            </div>

            {applications.length === 0 ? (
              <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--color-text-muted)', fontSize: '0.86rem' }}>
                No logs yet.
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '2px solid var(--glass-border)', textAlign: 'left', color: 'var(--color-text-muted)', fontSize: '0.74rem', textTransform: 'uppercase' }}>
                      <th style={{ padding: '0.6rem' }}>Date &amp; Time</th>
                      <th style={{ padding: '0.6rem' }}>Company</th>
                      <th style={{ padding: '0.6rem' }}>Job Role</th>
                      <th style={{ padding: '0.6rem' }}>Mode</th>
                      <th style={{ padding: '0.6rem' }}>Status / Details</th>
                      <th style={{ padding: '0.6rem', textAlign: 'right' }}>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {applications.map(app => (
                      <tr key={app.id} style={{ borderBottom: '1px solid var(--glass-border)' }}>
                        <td style={{ padding: '0.65rem 0.6rem', whiteSpace: 'nowrap', color: 'var(--color-text-secondary)' }}>
                          {app.applied_at ? new Date(app.applied_at).toLocaleString() : '—'}
                        </td>
                        <td style={{ padding: '0.65rem 0.6rem', fontWeight: '700' }}>{app.company}</td>
                        <td style={{ padding: '0.65rem 0.6rem' }}>
                          <div>{app.job_title}</div>
                          {(app.apply_url || app.applied_to_email) && (
                            <div style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {app.apply_url || app.applied_to_email}
                            </div>
                          )}
                        </td>
                        <td style={{ padding: '0.65rem 0.6rem' }}>
                          <span className="badge badge-blue" style={{ fontSize: '0.68rem' }}>{app.mode_used || 'Form Agent'}</span>
                        </td>
                        <td style={{ padding: '0.65rem 0.6rem' }}>
                          <span className={app.status === 'sent' ? 'badge badge-green' : 'badge badge-red'} style={{ fontSize: '0.68rem', marginRight: '0.4rem' }}>
                            {app.status === 'sent' ? 'Applied' : 'Failed'}
                          </span>
                          {app.error_message && (
                            <span style={{ fontSize: '0.74rem', color: 'var(--color-text-secondary)' }}>{app.error_message}</span>
                          )}
                        </td>
                        <td style={{ padding: '0.65rem 0.6rem', textAlign: 'right' }}>
                          <button
                            type="button"
                            onClick={() => handleDeleteLog(app.id)}
                            title="Delete log"
                            aria-label="Delete log"
                            className="btn btn-ghost btn-icon"
                            style={{ color: 'var(--color-accent-red)' }}
                          >
                            <TrashIcon size={15} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
