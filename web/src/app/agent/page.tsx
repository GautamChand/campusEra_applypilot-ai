'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { agentAPI } from '@/lib/api';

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
  skill_score: number;
  deadline_score: number;
  matching_skills: string[];
  status: string;
  ask_expires_at?: string;
}

interface Application {
  id: string;
  job_title: string;
  company: string;
  applied_to_email: string;
  match_score: number;
  status: string;
  error_message?: string;
  applied_at?: string;
}

interface BrowserStatus {
  has_sessions: boolean;
  portals: Record<string, boolean>;
  setup_required: boolean;
}

export default function AgentPage() {
  const router = useRouter();
  const [tab, setTab] = useState<'connect' | 'modes' | 'profile' | 'setup' | 'scan' | 'pending' | 'history'>('connect');
  const [connected, setConnected] = useState(false);
  const [email, setEmail] = useState('');
  const [appPassword, setAppPassword] = useState('');
  const [connecting, setConnecting] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scannedJobs, setScannedJobs] = useState<ScannedJob[]>([]);
  const [pendingJobs, setPendingJobs] = useState<ScannedJob[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [sinceDays, setSinceDays] = useState(7);
  const [applyingId, setApplyingId] = useState<string | null>(null);
  const [settings, setSettings] = useState<any>(null);

  // 3-Mode automation settings state
  const [selectedMode, setSelectedMode] = useState<'silent' | 'smart' | 'manual'>('smart');
  const [waitHours, setWaitHours] = useState<number>(4);
  const [dailyLimit, setDailyLimit] = useState<number>(10);
  const [agentActive, setAgentActive] = useState<boolean>(true);
  const [savingMode, setSavingMode] = useState(false);
  const [runningAuto, setRunningAuto] = useState(false);
  const [editingCoverJobId, setEditingCoverJobId] = useState<string | null>(null);
  const [customCoverLetters, setCustomCoverLetters] = useState<Record<string, string>>({});
  const [autofillProfile, setAutofillProfile] = useState<Record<string, string>>({});
  const [savingProfile, setSavingProfile] = useState(false);
  const [dryRunResult, setDryRunResult] = useState<Record<string, any>>({});

  // Browser automation state
  const [browserStatus, setBrowserStatus] = useState<BrowserStatus | null>(null);
  const [settingUpBrowser, setSettingUpBrowser] = useState(false);
  const [savingSessions, setSavingSessions] = useState(false);
  const [vncUrl, setVncUrl] = useState<string | null>(null);
  const [authPortal, setAuthPortal] = useState<'Google' | 'LinkedIn' | 'Microsoft'>('Google');
  const [authEmail, setAuthEmail] = useState('');
  const [authPassword, setAuthPassword] = useState('');
  const [authOtp, setAuthOtp] = useState('');
  const [authenticating, setAuthenticating] = useState(false);
  const [otpRequired, setOtpRequired] = useState(false);
  const [showAppPassword, setShowAppPassword] = useState(false);
  const [showGuide, setShowGuide] = useState(false);

  const [userRole, setUserRole] = useState<string>('student');

  useEffect(() => {
    const storedUser = localStorage.getItem('ht_user');
    if (!storedUser) { router.push('/login'); return; }
    try {
      setUserRole(JSON.parse(storedUser).role || 'student');
    } catch {}
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const { data } = await agentAPI.getSettings();
      if (data.connected) {
        setConnected(true);
        setSettings(data.settings);
        setSelectedMode((data.settings?.mode as 'silent' | 'smart' | 'manual') || 'smart');
        setWaitHours(data.settings?.auto_apply_delay_hours ?? Math.max(1, Math.round((data.settings?.auto_apply_delay_minutes || 240) / 60)));
        setDailyLimit(data.settings?.daily_limit || 10);
        setAgentActive(data.settings?.is_active ?? true);
        setAutofillProfile(data.settings?.autofill_profile || {});
        setTab('modes');
        loadPendingJobs();
        loadApplications();
        loadBrowserStatus();
      }
    } catch {}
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
      const modeNames = {
        silent: '⚡ Total Automation',
        smart: `⏱️ Semi Mode (${waitHours}h wait)`,
        manual: '🎛️ Total Control',
      };
      setSuccess(`Saved mode: ${modeNames[modeToSave]} · Daily limit: ${dailyLimit}/day`);
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update mode settings');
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
        setSuccess(`🤖 Auto-apply pass finished (${data.processed || 0} application(s) submitted).`);
        loadPendingJobs();
        loadApplications();
      } else {
        setError(data.message || 'Auto-apply is disabled in Total Control mode.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to run auto-apply');
    } finally {
      setRunningAuto(false);
    }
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
    } catch {}
  };

  const handleConnect = async () => {
    if (!email.trim()) {
      setError('Please enter your Gmail address.');
      return;
    }
    if (!appPassword.trim()) {
      setError('Please enter your 16-character Google App Password (not your normal password). See guide below.');
      return;
    }
    // Clean spaces (Google shows 16-character app passwords in 4-character blocks: 'abcd efgh ijkl mnop')
    const cleanPassword = appPassword.replace(/\s+/g, '');
    setConnecting(true); setError('');
    try {
      const { data } = await agentAPI.connectEmail(email.trim(), cleanPassword);
      setConnected(true);
      setSuccess(`Connected to ${email.trim()} — ${data.total_emails} emails found`);
      setTab('scan');
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Connection failed. Make sure you are using a 16-character Google App Password (not your personal login password) with 2-Step Verification enabled on your Google account.');
    } finally {
      setConnecting(false);
    }
  };

  const handleScan = async () => {
    setScanning(true); setError(''); setScannedJobs([]);
    try {
      const { data } = await agentAPI.scanInbox(sinceDays, 50);
      setScannedJobs(data.jobs || []);
      setSuccess(`Found ${data.job_emails_found} job emails from ${data.total_scanned} scanned`);
      if (data.jobs?.length) setTab('pending');
      loadPendingJobs();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Scan failed');
    } finally {
      setScanning(false);
    }
  };

  const handleApprove = async (jobId: string) => {
    setApplyingId(jobId);
    try {
      const customCL = customCoverLetters[jobId]?.trim() || undefined;
      const { data } = await agentAPI.approveJob(jobId, customCL);
      const method = data.apply_method || 'email';
      const engine = data.engine || '';
      const fieldsCount = data.fields_filled ?? 0;
      let msg = '';
      if (method === 'browser') {
        msg = `🌐 Applied via browser automation${engine ? ` (${engine}${fieldsCount ? ` · ${fieldsCount} fields filled` : ''})` : ''}!`;
      } else if (method === 'email_fallback') {
        msg = `📧 Browser failed → applied via email fallback`;
      } else if (method === 'email') {
        msg = `📧 Applied via email`;
      } else {
        msg = `✅ Application submitted (${method})`;
      }
      setSuccess(msg);
      setPendingJobs(prev => prev.filter(j => j.id !== jobId));
      loadApplications();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to apply');
    } finally {
      setApplyingId(null);
    }
  };

  const handlePreviewFill = async (jobId: string) => {
    setApplyingId(jobId);
    setError('');
    try {
      const customCL = customCoverLetters[jobId]?.trim() || undefined;
      const { data } = await agentAPI.previewFillJob(jobId, customCL);
      setDryRunResult(prev => ({ ...prev, [jobId]: data }));
      if (data.success) {
        setSuccess(`🧪 Preview fill (${data.engine}): filled ${data.fields_filled || 0} field(s) — NOT submitted.`);
      } else {
        setError(data.message || 'Could not preview fill on this portal.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Preview fill failed');
    } finally {
      setApplyingId(null);
    }
  };

  const handleSaveAutofillProfile = async () => {
    setSavingProfile(true);
    setError('');
    try {
      await agentAPI.updateSettings({ autofill_profile: autofillProfile });
      setSuccess('📝 Autofill profile saved! All form applications will use these fields.');
      loadSettings();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save autofill profile');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleMarkApplied = async (jobId: string) => {
    setApplyingId(jobId);
    try {
      const customCL = customCoverLetters[jobId]?.trim() || undefined;
      await agentAPI.markJobApplied(jobId, customCL);
      setSuccess('✅ Marked as manually applied!');
      setPendingJobs(prev => prev.filter(j => j.id !== jobId));
      loadApplications();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to mark as applied');
    } finally {
      setApplyingId(null);
    }
  };

  const formatTimeLeft = (expiresAt?: string) => {
    if (!expiresAt) return null;
    const diffMs = new Date(expiresAt).getTime() - Date.now();
    if (diffMs <= 0) return '⏰ Wait expired — queued for auto-apply';
    const totalMins = Math.ceil(diffMs / 60000);
    const hrs = Math.floor(totalMins / 60);
    const mins = totalMins % 60;
    return hrs > 0 ? `⏱️ Auto-applies in ${hrs}h ${mins}m` : `⏱️ Auto-applies in ${mins}m`;
  };

  const handleReject = async (jobId: string) => {
    try {
      await agentAPI.rejectJob(jobId);
      setPendingJobs(prev => prev.filter(j => j.id !== jobId));
    } catch {}
  };

  const handleDisconnect = async () => {
    try {
      await agentAPI.disconnect();
      setConnected(false);
      setSettings(null);
      setTab('connect');
    } catch {}
  };

  const handleSetupBrowser = async () => {
    setSettingUpBrowser(true); setError(''); setVncUrl(null);
    try {
      const { data } = await agentAPI.setupBrowser();
      if (data.success) {
        // Derive backend/noVNC origin when frontend is hosted separately (e.g. Vercel -> api.yourdomain.com)
        const apiEnv = process.env.NEXT_PUBLIC_API_URL || '';
        let vncBase = '';
        if (apiEnv.startsWith('http') && !apiEnv.includes('localhost')) {
          try {
            vncBase = `${new URL(apiEnv).origin}/vnc`;
          } catch {}
        }
        if (!vncBase) {
          const origin = window.location.origin;
          const isDefaultPort = !window.location.port || window.location.port === '80' || window.location.port === '443';
          vncBase = isDefaultPort
            ? `${origin}/vnc`
            : `${window.location.protocol}//${window.location.hostname}:6080`;
        }
        const url = `${vncBase}/vnc.html?autoconnect=true&resize=scale&reconnect=true&path=websockify`;
        setVncUrl(url);
        setSuccess('🖥️ Browser is streaming below! Sign into your accounts, then click "Save Sessions".');
      } else {
        setError(data.error || 'Failed to launch browser.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to launch browser.');
    } finally {
      setSettingUpBrowser(false);
    }
  };

  const handleAuthenticatePortal = async () => {
    if (!authEmail || !authPassword) {
      setError('Please provide email and password for authentication.');
      return;
    }
    setAuthenticating(true); setError('');
    try {
      const { data } = await agentAPI.authenticatePortal(authPortal, authEmail, authPassword, authOtp);
      if (data.status === 'otp_required') {
        setOtpRequired(true);
        setError(data.message || '2-Step Verification required. Enter the OTP code below.');
      } else if (data.success || data.status === 'authenticated') {
        setSuccess(`Successfully authenticated ${authPortal}! Sessions saved.`);
        setOtpRequired(false);
        setAuthPassword('');
        setAuthOtp('');
        loadBrowserStatus();
      } else {
        setError(data.error || 'Authentication failed. Please check your credentials.');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Authentication failed');
    } finally {
      setAuthenticating(false);
    }
  };

  const getScoreColor = (score: number) => {
    if (score >= 0.7) return 'var(--color-accent-emerald)';
    if (score >= 0.4) return 'var(--color-accent-amber)';
    return 'var(--color-accent-red)';
  };

  const getStatusBadge = (status: string) => {
    const map: Record<string, { color: string; label: string }> = {
      sent: { color: 'var(--color-accent-emerald)', label: '✅ Sent' },
      auto_applied: { color: '#38bdf8', label: '🤖 Auto-Applied' },
      failed: { color: 'var(--color-accent-red)', label: '❌ Failed' },
      pending: { color: 'var(--color-accent-amber)', label: '⏳ Pending' },
    };
    return map[status] || { color: 'var(--color-text-muted)', label: status };
  };

  const isNoreply = (email: string) => {
    const e = email.toLowerCase();
    return ['noreply', 'no-reply', 'no_reply', 'donotreply', 'notifications@', 'digest@', 'newsletter@', 'mailer@', 'news@'].some(p => e.includes(p));
  };

  const getApplyMethodBadge = (job: ScannedJob) => {
    if (job.apply_link) {
      const url = job.apply_link.toLowerCase();
      if (url.includes('myworkdayjobs.com') || url.includes('myworkday.com')) {
        return { icon: '🏢', label: 'Workday', color: '#3b82f6' };
      }
      if (url.includes('greenhouse.io')) {
        return { icon: '🌿', label: 'Greenhouse', color: '#22c55e' };
      }
      if (url.includes('unstop.com')) {
        return { icon: '🎯', label: 'Unstop', color: '#e11d48' };
      }
      if (url.includes('careers.microsoft.com') || url.includes('eightfold')) {
        return { icon: '🪟', label: 'Microsoft', color: '#0078d4' };
      }
      if (url.includes('lever.co')) {
        return { icon: '🔧', label: 'Lever', color: '#6366f1' };
      }
      if (url.includes('ashbyhq.com')) {
        return { icon: '⚡', label: 'Ashby', color: '#a855f7' };
      }
      if (url.includes('docs.google.com/forms') || url.includes('forms.gle')) {
        return { icon: '📋', label: 'Google Form', color: '#8b5cf6' };
      }
      if (url.includes('cisco.com')) {
        return { icon: '🔌', label: 'Cisco', color: '#049fd9' };
      }
      return { icon: '🌐', label: 'Browser', color: '#8b5cf6' };
    }
    // No apply link — check if email is valid
    if (job.apply_email && !isNoreply(job.apply_email)) {
      return { icon: '📧', label: 'Email', color: '#f59e0b' };
    }
    if (job.apply_email && isNoreply(job.apply_email)) {
      return { icon: '⚠️', label: 'No-Reply', color: '#ef4444' };
    }
    return { icon: '❓', label: 'No Method', color: '#6b7280' };
  };


  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Header */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div className="container" style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          height: '56px', maxWidth: '900px',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <Link href="/" className="btn btn-ghost btn-sm">🏠</Link>
            <span style={{ fontSize: '1.125rem', fontWeight: '700' }}>🤖 AI Job Agent</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
            <Link href="/resume" className="btn btn-ghost btn-sm">📄 Resumes</Link>
            <Link href="/jobs" className="btn btn-ghost btn-sm">💼 Jobs</Link>
            <Link href="/settings" className="btn btn-ghost btn-sm">⚙️ Profile</Link>
            {(userRole === 'admin' || userRole === 'moderator') && (
              <Link href="/admin/feedback" className="btn btn-ghost btn-sm" style={{ color: '#a78bfa' }}>🛡️ Admin</Link>
            )}
            {connected && (
              <button onClick={handleDisconnect} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-red)' }}>
                Disconnect
              </button>
            )}
          </div>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', paddingBottom: '2rem', maxWidth: '900px', margin: '0 auto' }}>
        <div className="container">

          {/* Tab Navigation */}
          <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.25rem', flexWrap: 'wrap' }}>
            {[
              { key: 'connect', label: '🔗 Connect', show: true },
              { key: 'modes', label: '⚙️ Modes (3)', show: connected },
              { key: 'profile', label: '📝 Autofill Data', show: connected },
              { key: 'setup', label: '🔧 Browser Setup', show: connected },
              { key: 'scan', label: '📧 Scan Inbox', show: connected },
              { key: 'pending', label: `⏳ Pending (${pendingJobs.length})`, show: connected },
              { key: 'history', label: `📋 History (${applications.length})`, show: connected },
            ].filter(t => t.show).map(t => (
              <button
                key={t.key}
                onClick={() => setTab(t.key as any)}
                className="btn btn-sm"
                style={{
                  background: tab === t.key ? 'var(--gradient-primary)' : 'transparent',
                  border: tab === t.key ? 'none' : '1px solid var(--glass-border)',
                  color: tab === t.key ? 'white' : 'var(--color-text-secondary)',
                }}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Notifications */}
          {error && (
            <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)', color: 'var(--color-accent-red)', marginBottom: '1rem', fontSize: '0.875rem' }}>
              ❌ {error}
              <button onClick={() => setError('')} style={{ float: 'right', background: 'none', border: 'none', color: 'inherit', cursor: 'pointer' }}>✕</button>
            </div>
          )}
          {success && (
            <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: 'rgba(34,197,94,0.1)', border: '1px solid rgba(34,197,94,0.3)', color: 'var(--color-accent-emerald)', marginBottom: '1rem', fontSize: '0.875rem' }}>
              ✅ {success}
              <button onClick={() => setSuccess('')} style={{ float: 'right', background: 'none', border: 'none', color: 'inherit', cursor: 'pointer' }}>✕</button>
            </div>
          )}

          {/* ---- MODES TAB (3 Automation Modes) ---- */}
          {tab === 'modes' && connected && (
            <div className="glass-card" style={{ padding: '1.75rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1.25rem' }}>
                <div>
                  <h2 style={{ fontSize: '1.25rem', fontWeight: '800', marginBottom: '0.25rem' }}>
                    ⚙️ Choose Your Job Agent Mode
                  </h2>
                  <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                    Switch anytime between Total Automation, Semi Mode (wait timer), and Total Control.
                  </p>
                </div>
                {settings && (
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', textAlign: 'right' }}>
                    Today: <strong style={{ color: 'var(--color-text-primary)' }}>{settings.today_applied || 0} / {settings.daily_limit}</strong> applied
                  </div>
                )}
              </div>

              {/* 3 Mode Cards */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '1rem', marginBottom: '1.5rem' }}>
                {[
                  {
                    id: 'silent' as const,
                    icon: '⚡',
                    title: '1. Total Automation',
                    subtitle: 'Hands-free autopilot',
                    desc: 'Agent scans your inbox, matches your resume, opens job portals, fills forms, and submits automatically within your daily limit.',
                    color: '#22c55e',
                  },
                  {
                    id: 'smart' as const,
                    icon: '⏱️',
                    title: '2. Semi Mode',
                    subtitle: `Waits ${waitHours}h for you`,
                    desc: 'Gives you time to open and fill forms yourself. If you do not fill or skip before the timer expires, the agent auto-fills and applies.',
                    color: '#f59e0b',
                  },
                  {
                    id: 'manual' as const,
                    icon: '🎛️',
                    title: '3. Total Control',
                    subtitle: '100% manual approval',
                    desc: 'Agent only extracts job links, deadlines, and match scores. It will NEVER fill or submit any application without your explicit click.',
                    color: '#3b82f6',
                  },
                ].map((m) => {
                  const isSelected = selectedMode === m.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setSelectedMode(m.id)}
                      style={{
                        textAlign: 'left',
                        padding: '1.25rem',
                        borderRadius: '12px',
                        cursor: 'pointer',
                        background: isSelected ? `${m.color}18` : 'rgba(255,255,255,0.02)',
                        border: isSelected ? `2px solid ${m.color}` : '1px solid var(--glass-border)',
                        transition: 'all 0.2s ease',
                        color: 'inherit',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                        <span style={{ fontSize: '1.5rem' }}>{m.icon}</span>
                        {isSelected && (
                          <span style={{ fontSize: '0.6875rem', fontWeight: '700', padding: '0.15rem 0.5rem', borderRadius: '9999px', background: m.color, color: '#060a1a' }}>
                            ACTIVE
                          </span>
                        )}
                      </div>
                      <div style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '0.2rem' }}>{m.title}</div>
                      <div style={{ fontSize: '0.75rem', fontWeight: '600', color: m.color, marginBottom: '0.5rem' }}>{m.subtitle}</div>
                      <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', lineHeight: '1.5' }}>{m.desc}</div>
                    </button>
                  );
                })}
              </div>

              {/* Mode Parameters */}
              <div style={{
                display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem',
                padding: '1rem', borderRadius: 'var(--radius-md)',
                background: 'rgba(255,255,255,0.03)', border: '1px solid var(--glass-border)',
                marginBottom: '1.25rem',
              }}>
                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                    Semi Mode Wait Window (Hours)
                  </label>
                  <select
                    className="input"
                    value={waitHours}
                    onChange={(e) => setWaitHours(Number(e.target.value))}
                    disabled={selectedMode !== 'smart'}
                    style={{ width: '100%', opacity: selectedMode === 'smart' ? 1 : 0.5 }}
                  >
                    <option value={1}>1 hour</option>
                    <option value={2}>2 hours</option>
                    <option value={4}>4 hours (Recommended)</option>
                    <option value={6}>6 hours</option>
                    <option value={12}>12 hours</option>
                    <option value={24}>24 hours</option>
                    <option value={48}>48 hours</option>
                    <option value={72}>72 hours</option>
                  </select>
                </div>

                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                    Daily Auto-Apply Limit (1–50)
                  </label>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={50}
                    value={dailyLimit}
                    onChange={(e) => setDailyLimit(Math.max(1, Math.min(50, Number(e.target.value) || 10)))}
                    style={{ width: '100%' }}
                  />
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', paddingTop: '1.2rem' }}>
                  <input
                    id="agent-active-toggle"
                    type="checkbox"
                    checked={agentActive}
                    onChange={(e) => setAgentActive(e.target.checked)}
                  />
                  <label htmlFor="agent-active-toggle" style={{ fontSize: '0.8125rem', cursor: 'pointer' }}>
                    Background Agent Enabled
                  </label>
                </div>
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <button
                  className="btn btn-primary"
                  onClick={() => handleSaveModeSettings()}
                  disabled={savingMode}
                >
                  {savingMode ? '💾 Saving...' : '💾 Save Mode Settings'}
                </button>
                {selectedMode !== 'manual' && (
                  <button
                    className="btn btn-secondary"
                    onClick={handleRunAutoNow}
                    disabled={runningAuto}
                  >
                    {runningAuto ? '🔄 Running...' : '⚡ Run Auto-Apply Now'}
                  </button>
                )}
              </div>
            </div>
          )}

          {/* ---- AUTOFILL PROFILE TAB ---- */}
          {tab === 'profile' && connected && (
            <div className="glass-card" style={{ padding: '1.75rem' }}>
              <div style={{ marginBottom: '1.25rem' }}>
                <h2 style={{ fontSize: '1.25rem', fontWeight: '800', marginBottom: '0.25rem' }}>
                  📝 Form Autofill Data
                </h2>
                <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                  Auto-hydrated from your Profile &amp; Resume. Edit any value used when the agent fills Workday, Greenhouse, Lever, Ashby, Unstop, or Google Forms.
                </p>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.9rem', marginBottom: '1.25rem' }}>
                {[
                  { key: 'first_name', label: 'First Name', placeholder: 'e.g. Aarav' },
                  { key: 'last_name', label: 'Last Name', placeholder: 'e.g. Sharma' },
                  { key: 'phone', label: 'Phone Number', placeholder: '+91 9876543210' },
                  { key: 'linkedin', label: 'LinkedIn URL', placeholder: 'https://linkedin.com/in/...' },
                  { key: 'github', label: 'GitHub URL', placeholder: 'https://github.com/...' },
                  { key: 'website', label: 'Portfolio / Website', placeholder: 'https://...' },
                  { key: 'city', label: 'City', placeholder: 'e.g. Bengaluru' },
                  { key: 'state', label: 'State', placeholder: 'e.g. Karnataka' },
                  { key: 'postal_code', label: 'Postal / PIN Code', placeholder: 'e.g. 560001' },
                  { key: 'country', label: 'Country', placeholder: 'India' },
                  { key: 'university', label: 'University / College', placeholder: 'e.g. Graphic Era Hill University' },
                  { key: 'degree', label: 'Degree', placeholder: 'e.g. B.Tech' },
                  { key: 'major', label: 'Major / Branch', placeholder: 'e.g. Computer Science' },
                  { key: 'graduation_year', label: 'Graduation Year', placeholder: 'e.g. 2026' },
                  { key: 'cgpa', label: 'CGPA / GPA', placeholder: 'e.g. 8.5' },
                  { key: 'experience_years', label: 'Years of Experience', placeholder: '0' },
                  { key: 'salary_expectation', label: 'Salary Expectation / CTC', placeholder: 'Negotiable' },
                  { key: 'notice_period', label: 'Notice Period / Joining', placeholder: 'Immediate' },
                ].map(f => (
                  <div key={f.key}>
                    <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.3rem' }}>
                      {f.label}
                    </label>
                    <input
                      className="input"
                      placeholder={f.placeholder}
                      value={autofillProfile[f.key] || ''}
                      onChange={e => setAutofillProfile(prev => ({ ...prev, [f.key]: e.target.value }))}
                      style={{ width: '100%', fontSize: '0.85rem' }}
                    />
                  </div>
                ))}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.9rem', marginBottom: '1.25rem' }}>
                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.3rem' }}>Authorized to Work?</label>
                  <select className="input" value={autofillProfile.work_authorization || 'Yes'} onChange={e => setAutofillProfile(prev => ({ ...prev, work_authorization: e.target.value }))} style={{ width: '100%' }}>
                    <option value="Yes">Yes</option>
                    <option value="No">No</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.3rem' }}>Require Visa Sponsorship?</label>
                  <select className="input" value={autofillProfile.require_sponsorship || 'No'} onChange={e => setAutofillProfile(prev => ({ ...prev, require_sponsorship: e.target.value }))} style={{ width: '100%' }}>
                    <option value="No">No</option>
                    <option value="Yes">Yes</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.3rem' }}>Willing to Relocate?</label>
                  <select className="input" value={autofillProfile.willing_to_relocate || 'Yes'} onChange={e => setAutofillProfile(prev => ({ ...prev, willing_to_relocate: e.target.value }))} style={{ width: '100%' }}>
                    <option value="Yes">Yes</option>
                    <option value="No">No</option>
                  </select>
                </div>
              </div>

              <button className="btn btn-primary" onClick={handleSaveAutofillProfile} disabled={savingProfile}>
                {savingProfile ? '💾 Saving...' : '💾 Save Autofill Profile'}
              </button>
            </div>
          )}

          {/* ---- CONNECT TAB ---- */}
          {tab === 'connect' && (
            <div className="glass-card" style={{ padding: '2rem', maxWidth: '560px', margin: '0 auto' }}>
              <div style={{ textAlign: 'center', marginBottom: '1.5rem' }}>
                <div style={{ fontSize: '3rem', marginBottom: '0.75rem' }}>📧</div>
                <h2 style={{ fontSize: '1.35rem', fontWeight: '800', marginBottom: '0.5rem', color: 'var(--color-text-primary)' }}>
                  Connect Your Gmail
                </h2>
                <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem', lineHeight: '1.5' }}>
                  The AI agent scans your inbox for job opportunities and automatically applies on your behalf.
                </p>
              </div>

              {/* Notice regarding App Password vs Regular Password */}
              <div style={{
                marginBottom: '1.5rem',
                padding: '1rem',
                borderRadius: 'var(--radius-md)',
                background: 'rgba(59, 130, 246, 0.08)',
                border: '1px solid rgba(59, 130, 246, 0.25)',
              }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
                  <span style={{ fontSize: '1.25rem', lineHeight: '1' }}>💡</span>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: '0.875rem', fontWeight: '700', color: '#60a5fa', marginBottom: '0.25rem' }}>
                      Requires Google App Password (Not regular password)
                    </div>
                    <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', lineHeight: '1.4' }}>
                      Because Google uses 2-Step Verification, regular passwords cannot connect directly. You generate a 16-letter App Password in 30 seconds.
                    </p>
                    <button
                      type="button"
                      onClick={() => setShowGuide(!showGuide)}
                      style={{
                        background: 'none', border: 'none', color: '#93c5fd',
                        fontSize: '0.8125rem', fontWeight: '600', padding: '0',
                        cursor: 'pointer', marginTop: '0.5rem', textDecoration: 'underline'
                      }}
                    >
                      {showGuide ? '▲ Hide Step-by-Step Guide' : '▼ How to generate an App Password in 30 seconds'}
                    </button>
                  </div>
                </div>

                {showGuide && (
                  <div style={{
                    marginTop: '0.75rem',
                    paddingTop: '0.75rem',
                    borderTop: '1px solid rgba(59, 130, 246, 0.2)',
                    fontSize: '0.8125rem',
                    color: 'var(--color-text-secondary)',
                    lineHeight: '1.6'
                  }}>
                    <ol style={{ paddingLeft: '1.25rem', margin: '0.25rem 0' }}>
                      <li>Ensure <strong>2-Step Verification</strong> is ON for your Google account.</li>
                      <li>
                        Go to <a
                          href="https://myaccount.google.com/apppasswords"
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{ color: '#38bdf8', fontWeight: '600', textDecoration: 'underline' }}
                        >
                          myaccount.google.com/apppasswords ↗
                        </a>
                      </li>
                      <li>In the &quot;App name&quot; box, type <strong>HillTalks</strong> and click <strong>Create</strong>.</li>
                      <li>Copy the generated <strong>16-letter password</strong> (e.g. <code>abcd efgh ijkl mnop</code>) and paste it below!</li>
                    </ol>
                  </div>
                )}
              </div>

              <div style={{ marginBottom: '1.25rem' }}>
                <label style={{ fontSize: '0.8125rem', fontWeight: '600', color: 'var(--color-text-primary)', marginBottom: '0.375rem', display: 'block' }}>
                  Gmail Address
                </label>
                <input
                  className="input"
                  type="email"
                  placeholder="your.email@gmail.com"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  style={{ width: '100%', padding: '0.75rem 1rem', fontSize: '0.9375rem' }}
                />
              </div>

              <div style={{ marginBottom: '1.5rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.375rem' }}>
                  <label style={{ fontSize: '0.8125rem', fontWeight: '600', color: 'var(--color-text-primary)' }}>
                    Google App Password (16 Letters)
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowAppPassword(!showAppPassword)}
                    style={{ background: 'none', border: 'none', color: 'var(--color-text-muted)', fontSize: '0.75rem', cursor: 'pointer' }}
                  >
                    {showAppPassword ? '🙈 Hide' : '👁️ Show'}
                  </button>
                </div>
                <div style={{ position: 'relative' }}>
                  <input
                    className="input"
                    type={showAppPassword ? 'text' : 'password'}
                    placeholder="xxxx xxxx xxxx xxxx"
                    value={appPassword}
                    onChange={e => setAppPassword(e.target.value)}
                    style={{ width: '100%', padding: '0.75rem 1rem', fontSize: '0.9375rem', fontFamily: showAppPassword ? 'monospace' : 'inherit' }}
                  />
                </div>
                <p style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '0.5rem' }}>
                  Generate at <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener noreferrer" style={{ color: 'var(--color-accent-blue)', textDecoration: 'underline' }}>myaccount.google.com/apppasswords</a>.
                </p>
              </div>

              <button
                className="btn btn-primary"
                style={{
                  width: '100%',
                  padding: '0.875rem',
                  fontSize: '1rem',
                  fontWeight: '700',
                  borderRadius: '10px',
                  boxShadow: '0 4px 14px rgba(59, 130, 246, 0.4)',
                  cursor: connecting ? 'wait' : 'pointer',
                  opacity: connecting ? 0.7 : 1,
                }}
                onClick={handleConnect}
                disabled={connecting}
              >
                {connecting ? '🔄 Testing & Connecting...' : '🔗 Connect Gmail'}
              </button>

              {connected && settings && (
                <div style={{ marginTop: '1.5rem', padding: '1rem', borderRadius: 'var(--radius-md)', background: 'rgba(34,197,94,0.1)', border: '1px solid rgba(34,197,94,0.2)' }}>
                  <div style={{ fontSize: '0.875rem', color: 'var(--color-accent-emerald)', fontWeight: '600' }}>
                    ✅ Connected to {settings.email}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '0.25rem' }}>
                    Mode: {settings.mode} | Limit: {settings.daily_limit}/day | Applied: {settings.total_applied}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ---- BROWSER SETUP TAB ---- */}
          {tab === 'setup' && (
            <div>
              <div className="glass-card" style={{ padding: '2rem', maxWidth: '600px', margin: '0 auto' }}>
                <div style={{ textAlign: 'center', marginBottom: '1.5rem' }}>
                  <div style={{ fontSize: '3rem', marginBottom: '0.75rem' }}>🔧</div>
                  <h2 style={{ fontSize: '1.25rem', fontWeight: '700', marginBottom: '0.5rem' }}>
                    Browser Session Setup
                  </h2>
                  <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>
                    Log into job portals once — the agent reuses your saved sessions for all future applications.
                  </p>
                </div>

                {/* Portal Status */}
                <div style={{
                  padding: '1rem', borderRadius: 'var(--radius-md)',
                  background: 'rgba(139, 92, 246, 0.08)', border: '1px solid rgba(139, 92, 246, 0.2)',
                  marginBottom: '1.5rem',
                }}>
                  <div style={{ fontSize: '0.875rem', fontWeight: '600', marginBottom: '0.75rem', color: 'var(--color-text-primary)' }}>
                    Portal Sessions
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                    {[
                      { name: 'Google', key: 'Google', icon: '🔵' },
                      { name: 'LinkedIn', key: 'LinkedIn', icon: '🔷' },
                      { name: 'Microsoft / Workday', key: 'Microsoft/Workday', icon: '🟦' },
                    ].map(portal => {
                      const isLoggedIn = browserStatus?.portals?.[portal.key];
                      return (
                        <div key={portal.key} style={{
                          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                          padding: '0.5rem 0.75rem', borderRadius: 'var(--radius-sm)',
                          background: 'rgba(255,255,255,0.03)',
                        }}>
                          <span style={{ fontSize: '0.875rem' }}>{portal.icon} {portal.name}</span>
                          <span style={{
                            fontSize: '0.75rem', fontWeight: '600',
                            color: isLoggedIn ? 'var(--color-accent-emerald)' : 'var(--color-text-muted)',
                          }}>
                            {isLoggedIn ? '✅ Active' : '⚪ Not logged in'}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* ===== INTERACTIVE BROWSER (noVNC) ===== */}
                <div style={{
                  padding: '1.5rem', borderRadius: 'var(--radius-md)',
                  background: 'linear-gradient(135deg, rgba(34,197,94,0.08), rgba(59,130,246,0.08))',
                  border: '1px solid rgba(34,197,94,0.25)',
                  marginBottom: '1.5rem',
                }}>
                  <div style={{ textAlign: 'center', marginBottom: '1rem' }}>
                    <div style={{ fontSize: '1rem', fontWeight: '700', color: '#4ade80', marginBottom: '0.375rem' }}>
                      🖥️ Interactive Browser
                    </div>
                    <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', lineHeight: '1.5' }}>
                      Click &quot;Launch Browser&quot; to open a real browser right here. Sign into your accounts, then save sessions.
                    </p>
                  </div>

                  <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}>
                    <button
                      className="btn btn-primary"
                      onClick={handleSetupBrowser}
                      disabled={settingUpBrowser}
                      style={{
                        padding: '0.75rem 2rem', fontSize: '1rem', fontWeight: '700',
                        background: vncUrl
                          ? 'linear-gradient(135deg, #f59e0b, #ef4444)'
                          : 'linear-gradient(135deg, #22c55e, #3b82f6)',
                        border: 'none', borderRadius: '12px',
                        boxShadow: '0 4px 15px rgba(34,197,94,0.3)',
                      }}
                    >
                      {settingUpBrowser ? '⏳ Starting Browser...' : vncUrl ? '🔄 Restart Browser' : '🚀 Launch Browser'}
                    </button>
                    <button
                      className="btn"
                      onClick={async () => {
                        try {
                          const { data } = await agentAPI.saveSessions();
                          if (data.success) {
                            setSuccess('✅ Sessions saved! AI Agent can now auto-apply to jobs.');
                            setVncUrl(null);
                            loadBrowserStatus();
                          } else {
                            setError(data.error || 'Failed to save sessions');
                          }
                        } catch (err: any) {
                          setError(err.response?.data?.detail || 'Failed to save sessions');
                        }
                      }}
                      style={{
                        padding: '0.75rem 1.5rem', fontSize: '0.875rem',
                        background: 'rgba(139,92,246,0.15)', border: '1px solid rgba(139,92,246,0.3)',
                        borderRadius: '12px', color: '#a78bfa',
                      }}
                    >
                      💾 Save Sessions
                    </button>
                  </div>

                  {/* noVNC Browser Canvas */}
                  {vncUrl && (
                    <div style={{
                      borderRadius: '8px', overflow: 'hidden',
                      border: '2px solid rgba(34,197,94,0.3)',
                      background: '#000',
                    }}>
                      <iframe
                        src={vncUrl}
                        style={{
                          width: '100%', height: '520px', border: 'none',
                          background: '#1a1a2e',
                        }}
                        title="Browser Session"
                        allow="clipboard-read; clipboard-write"
                      />
                    </div>
                  )}

                  {!vncUrl && (
                    <div style={{
                      padding: '3rem 1rem', textAlign: 'center',
                      borderRadius: '8px', border: '2px dashed rgba(255,255,255,0.1)',
                      color: 'var(--color-text-muted)', fontSize: '0.875rem',
                    }}>
                      Click &quot;Launch Browser&quot; above to start an interactive browser session
                    </div>
                  )}
                </div>

                {/* In-App Direct Authentication */}
                <div style={{
                  padding: '1.25rem', borderRadius: 'var(--radius-md)',
                  background: 'rgba(59, 130, 246, 0.06)', border: '1px solid rgba(59, 130, 246, 0.25)',
                  marginBottom: '1.5rem',
                }}>
                  <div style={{ fontSize: '0.875rem', fontWeight: '700', marginBottom: '0.75rem', color: 'var(--color-text-primary)' }}>
                    🔐 In-App Portal Sign In (Zero GUI Required)
                  </div>
                  <p style={{ fontSize: '0.75rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
                    Sign in headlessly to Google or LinkedIn once — session tokens are stored securely in your private agent vault.
                  </p>

                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                    <div>
                      <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Select Account</label>
                      <select
                        className="input"
                        value={authPortal}
                        onChange={e => setAuthPortal(e.target.value as any)}
                        style={{ width: '100%' }}
                      >
                        <option value="Google">🔵 Google (Covers LinkedIn, Eightfold, Workday)</option>
                        <option value="LinkedIn">🔷 LinkedIn</option>
                        <option value="Microsoft">🟦 Microsoft</option>
                      </select>
                    </div>

                    <div>
                      <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Email / Username</label>
                      <input
                        className="input"
                        type="email"
                        placeholder="you@gmail.com"
                        value={authEmail}
                        onChange={e => setAuthEmail(e.target.value)}
                        style={{ width: '100%' }}
                      >
                      </input>
                    </div>

                    <div>
                      <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Password</label>
                      <input
                        className="input"
                        type="password"
                        placeholder="Account Password"
                        value={authPassword}
                        onChange={e => setAuthPassword(e.target.value)}
                        style={{ width: '100%' }}
                      >
                      </input>
                    </div>

                    {otpRequired && (
                      <div>
                        <label style={{ fontSize: '0.75rem', color: 'var(--color-accent-amber)', display: 'block', marginBottom: '0.25rem' }}>2-Step Verification Code (OTP)</label>
                        <input
                          className="input"
                          type="text"
                          placeholder="6-digit OTP code"
                          value={authOtp}
                          onChange={e => setAuthOtp(e.target.value)}
                          style={{ width: '100%', borderColor: 'var(--color-accent-amber)' }}
                        >
                        </input>
                      </div>
                    )}

                    <button
                      className="btn btn-primary"
                      onClick={handleAuthenticatePortal}
                      disabled={authenticating || !authEmail || !authPassword}
                      style={{ marginTop: '0.5rem' }}
                    >
                      {authenticating ? '🔄 Authenticating & Saving Session...' : '🔐 Sign In & Save Session'}
                    </button>
                  </div>
                </div>

                {/* Multi-User Cloud Browser Tip */}
                <div style={{
                  padding: '1rem 1.25rem', borderRadius: 'var(--radius-md)',
                  background: 'rgba(59,130,246,0.08)', border: '1px solid rgba(59,130,246,0.25)',
                  marginBottom: '1.5rem', fontSize: '0.8125rem',
                }}>
                  <div style={{ fontWeight: '700', color: '#60a5fa', marginBottom: '0.375rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span>🔒</span> Isolated Per-User Browser Vault
                  </div>
                  <div style={{ color: 'var(--color-text-secondary)', lineHeight: '1.5' }}>
                    Your browser cookies and portal logins are stored strictly inside your own private account directory.
                    Use <strong>Launch Browser</strong> above to sign in interactively through the embedded browser stream, then click <strong>Save Sessions</strong>.
                  </div>
                </div>

                {/* ATS Info */}
                <div style={{
                  marginTop: '1.5rem', padding: '1rem', borderRadius: 'var(--radius-md)',
                  background: 'rgba(255,255,255,0.03)', border: '1px solid var(--glass-border)',
                }}>
                  <div style={{ fontSize: '0.8125rem', fontWeight: '600', marginBottom: '0.5rem' }}>
                    Supported Job Portals (Auto-Detected)
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                    {[
                      { label: 'Workday', desc: 'Microsoft, Fortune 500', color: '#3b82f6' },
                      { label: 'Greenhouse', desc: 'Direct + Iframe', color: '#22c55e' },
                      { label: 'Lever & Ashby', desc: 'Tech startups', color: '#a855f7' },
                      { label: 'Google Forms', desc: 'Campus placements', color: '#6366f1' },
                      { label: 'Unstop & Eightfold', desc: 'Portals & CTAs', color: '#ec4899' },
                      { label: 'Generic Multi-Step', desc: 'Next/Submit + Iframes', color: '#8b5cf6' },
                      { label: 'Email Fallback', desc: 'SMTP apply', color: '#f59e0b' },
                    ].map(ats => (
                      <div key={ats.label} style={{
                        padding: '0.375rem 0.75rem', borderRadius: 'var(--radius-sm)',
                        background: `${ats.color}15`, border: `1px solid ${ats.color}30`,
                        fontSize: '0.75rem',
                      }}>
                        <span style={{ color: ats.color, fontWeight: '600' }}>{ats.label}</span>
                        <span style={{ color: 'var(--color-text-muted)', marginLeft: '0.375rem' }}>— {ats.desc}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Session status */}
                {browserStatus && (
                  <div style={{
                    marginTop: '1rem', padding: '0.75rem', borderRadius: 'var(--radius-sm)',
                    background: browserStatus.has_sessions
                      ? 'rgba(34,197,94,0.08)' : 'rgba(239,68,68,0.08)',
                    border: `1px solid ${browserStatus.has_sessions
                      ? 'rgba(34,197,94,0.2)' : 'rgba(239,68,68,0.2)'}`,
                    fontSize: '0.8125rem', textAlign: 'center',
                    color: browserStatus.has_sessions
                      ? 'var(--color-accent-emerald)' : 'var(--color-accent-red)',
                  }}>
                    {browserStatus.has_sessions
                      ? '✅ Browser sessions are active — agent can auto-apply to portals'
                      : '⚠️ No saved sessions — click "Launch Browser" to set up'}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ---- SCAN TAB ---- */}
          {tab === 'scan' && (
            <div>
              <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
                <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>📧 Scan Your Inbox</h3>
                <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Look back (days)</label>
                    <select className="input" value={sinceDays} onChange={e => setSinceDays(Number(e.target.value))} style={{ width: '120px' }}>
                      <option value={3}>3 days</option>
                      <option value={7}>7 days</option>
                      <option value={14}>14 days</option>
                      <option value={30}>30 days</option>
                    </select>
                  </div>
                  <button className="btn btn-primary" onClick={handleScan} disabled={scanning}>
                    {scanning ? '🔄 Scanning...' : '🔍 Scan Now'}
                  </button>
                </div>
              </div>

              {/* Scan Results Preview */}
              {scannedJobs.length > 0 && (
                <div>
                  <h3 style={{ fontSize: '0.875rem', fontWeight: '600', marginBottom: '0.75rem', color: 'var(--color-text-secondary)' }}>
                    Found {scannedJobs.length} job emails — review them in the Pending tab
                  </h3>
                </div>
              )}
            </div>
          )}

          {/* ---- PENDING TAB ---- */}
          {tab === 'pending' && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
                <h3 style={{ fontSize: '1rem', fontWeight: '700' }}>
                  ⏳ Pending Jobs ({pendingJobs.length})
                </h3>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <span style={{
                    fontSize: '0.75rem', fontWeight: '600',
                    color: selectedMode === 'silent' ? '#22c55e' : selectedMode === 'smart' ? '#f59e0b' : '#3b82f6',
                  }}>
                    {selectedMode === 'silent' && '⚡ Total Automation: Auto-applies automatically'}
                    {selectedMode === 'smart' && `⏱️ Semi Mode: Auto-applies after ${waitHours}h if untouched`}
                    {selectedMode === 'manual' && '🎛️ Total Control: Agent never auto-applies'}
                  </span>
                  {selectedMode !== 'manual' && pendingJobs.length > 0 && (
                    <button className="btn btn-secondary btn-sm" onClick={handleRunAutoNow} disabled={runningAuto}>
                      {runningAuto ? '🔄 Applying...' : '⚡ Run Auto-Apply'}
                    </button>
                  )}
                </div>
              </div>

              {pendingJobs.length === 0 ? (
                <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
                  <div style={{ fontSize: '3rem', marginBottom: '0.75rem' }}>📭</div>
                  <p style={{ color: 'var(--color-text-secondary)' }}>No pending jobs. Scan your inbox to find opportunities!</p>
                  <button className="btn btn-primary btn-sm" onClick={() => setTab('scan')} style={{ marginTop: '1rem' }}>
                    📧 Scan Inbox
                  </button>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                  {pendingJobs.map(job => {
                    const methodBadge = getApplyMethodBadge(job);
                    return (
                      <div key={job.id} className="glass-card" style={{ padding: '1.25rem' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.75rem' }}>
                          <div>
                            <h4 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '0.25rem' }}>
                              {job.job_title || job.email_subject}
                            </h4>
                            <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                              {job.company} {job.location ? `· 📍 ${job.location}` : ''}
                            </div>
                          </div>
                          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                            {/* Apply Method Badge */}
                            <span style={{
                              padding: '0.2rem 0.5rem', borderRadius: '6px',
                              background: `${methodBadge.color}18`,
                              border: `1px solid ${methodBadge.color}40`,
                              fontSize: '0.6875rem', fontWeight: '600',
                              color: methodBadge.color,
                              whiteSpace: 'nowrap',
                            }}>
                              {methodBadge.icon} {methodBadge.label}
                            </span>
                            {/* Match Score */}
                            <div style={{
                              padding: '0.25rem 0.75rem', borderRadius: '9999px',
                              background: `${getScoreColor(job.match_score)}20`,
                              color: getScoreColor(job.match_score),
                              fontSize: '0.8125rem', fontWeight: '700',
                            }}>
                              {Math.round(job.match_score * 100)}%
                            </div>
                          </div>
                        </div>

                        {/* Skills */}
                        {job.matching_skills.length > 0 && (
                          <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
                            {job.matching_skills.map(s => (
                              <span key={s} className="badge badge-green" style={{ fontSize: '0.6875rem' }}>✓ {s}</span>
                            ))}
                          </div>
                        )}

                        {/* Meta */}
                        <div style={{ display: 'flex', gap: '1rem', fontSize: '0.75rem', color: 'var(--color-text-muted)', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
                          {job.job_type && <span>📋 {job.job_type}</span>}
                          {job.stipend && <span>💰 {job.stipend}</span>}
                          {job.deadline && <span>⏰ Deadline: {job.deadline}</span>}
                          {selectedMode === 'smart' && job.ask_expires_at && (
                            <span style={{ color: '#f59e0b', fontWeight: '600' }}>
                              {formatTimeLeft(job.ask_expires_at)}
                            </span>
                          )}
                          {job.days_until_deadline !== undefined && job.days_until_deadline !== null && (
                            <span style={{ color: job.days_until_deadline <= 3 ? 'var(--color-accent-red)' : 'inherit' }}>
                              {job.days_until_deadline === 0 ? '🔴 Due today!' : `${job.days_until_deadline}d left`}
                            </span>
                          )}
                          {job.apply_link ? (
                            <span>🌐 <a href={job.apply_link} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--color-accent-blue)', textDecoration: 'underline' }}>Apply Link ↗</a></span>
                          ) : job.apply_email ? (
                            <span>📧 {job.apply_email}</span>
                          ) : null}
                        </div>

                        {/* Optional Cover Letter Override */}
                        {editingCoverJobId === job.id && (
                          <div style={{ marginBottom: '0.75rem' }}>
                            <textarea
                              className="input"
                              rows={4}
                              placeholder="Write custom cover letter (leave blank to auto-generate)..."
                              value={customCoverLetters[job.id] || ''}
                              onChange={(e) => setCustomCoverLetters(prev => ({ ...prev, [job.id]: e.target.value }))}
                              style={{ width: '100%', fontSize: '0.8125rem' }}
                            />
                          </div>
                        )}

                        {/* Dry Run Preview Result */}
                        {dryRunResult[job.id] && (
                          <div style={{
                            marginBottom: '0.75rem', padding: '0.75rem', borderRadius: '8px',
                            background: dryRunResult[job.id].success ? 'rgba(56,189,248,0.08)' : 'rgba(245,158,11,0.08)',
                            border: `1px solid ${dryRunResult[job.id].success ? 'rgba(56,189,248,0.3)' : 'rgba(245,158,11,0.3)'}`,
                            fontSize: '0.78rem',
                          }}>
                            <div>
                              <strong>🧪 Preview ({dryRunResult[job.id].engine})</strong>: {dryRunResult[job.id].message}
                            </div>
                            {Array.isArray(dryRunResult[job.id].filled_fields) && dryRunResult[job.id].filled_fields.length > 0 && (
                              <div style={{ marginTop: '0.25rem', color: 'var(--color-text-secondary)' }}>
                                Filled: {dryRunResult[job.id].filled_fields.join(', ')}
                              </div>
                            )}
                            {Array.isArray(dryRunResult[job.id].missing_required) && dryRunResult[job.id].missing_required.length > 0 && (
                              <div style={{ marginTop: '0.25rem', color: '#fbbf24' }}>
                                Missing required: {dryRunResult[job.id].missing_required.join(', ')}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Actions */}
                        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={() => handleApprove(job.id)}
                            disabled={applyingId === job.id}
                          >
                            {applyingId === job.id ? '🔄 Applying...' : '✅ Auto-Fill & Apply'}
                          </button>
                          {job.apply_link && (
                            <button
                              className="btn btn-secondary btn-sm"
                              onClick={() => handlePreviewFill(job.id)}
                              disabled={applyingId === job.id}
                              title="Fill form in browser without clicking Submit"
                            >
                              🧪 Preview Fill
                            </button>
                          )}
                          {job.apply_link && (
                            <a
                              href={job.apply_link}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="btn btn-secondary btn-sm"
                            >
                              🌐 Fill Myself ↗
                            </a>
                          )}
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => handleMarkApplied(job.id)}
                            disabled={applyingId === job.id}
                            style={{ color: 'var(--color-accent-emerald)' }}
                          >
                            ✓ Mark Applied
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => setEditingCoverJobId(editingCoverJobId === job.id ? null : job.id)}
                          >
                            ✏️ Cover Letter
                          </button>
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => handleReject(job.id)}
                            style={{ color: 'var(--color-accent-red)' }}
                          >
                            ❌ Skip
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* ---- HISTORY TAB ---- */}
          {tab === 'history' && (
            <div>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>
                📋 Application History ({applications.length})
              </h3>

              {applications.length === 0 ? (
                <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
                  <div style={{ fontSize: '3rem', marginBottom: '0.75rem' }}>📝</div>
                  <p style={{ color: 'var(--color-text-secondary)' }}>No applications sent yet.</p>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                  {applications.map(app => {
                    const badge = getStatusBadge(app.status);
                    return (
                      <div key={app.id} className="glass-card" style={{ padding: '1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <div>
                          <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>{app.job_title}</div>
                          <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                            {app.company} · {app.applied_to_email}
                          </div>
                          {app.applied_at && (
                            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                              Applied: {new Date(app.applied_at).toLocaleDateString()}
                            </div>
                          )}
                          {app.status === 'failed' && app.error_message && (
                            <div style={{ fontSize: '0.75rem', color: '#f87171', marginTop: '0.25rem' }}>
                              Reason: {app.error_message}
                            </div>
                          )}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                          <span style={{
                            padding: '0.25rem 0.625rem', borderRadius: '9999px',
                            background: `${getScoreColor(app.match_score)}20`,
                            color: getScoreColor(app.match_score),
                            fontSize: '0.75rem', fontWeight: '600',
                          }}>
                            {Math.round(app.match_score * 100)}% match
                          </span>
                          <span style={{ fontSize: '0.8125rem', color: badge.color }}>{badge.label}</span>
                          {app.status === 'failed' && (
                            <button
                              className="btn btn-ghost btn-sm"
                              style={{ fontSize: '0.75rem', color: '#f87171' }}
                              onClick={() => window.dispatchEvent(new CustomEvent('open-feedback-modal', {
                                detail: {
                                  category: 'portal_issue',
                                  severity: 'high',
                                  title: `Apply failed: ${app.company} — ${app.job_title}`,
                                  description: `Target: ${app.applied_to_email}\nError: ${app.error_message || 'Unknown failure'}`,
                                  context_json: {
                                    application_id: app.id,
                                    company: app.company,
                                    job_title: app.job_title,
                                    target: app.applied_to_email,
                                    error_message: app.error_message || '',
                                  },
                                },
                              }))}
                            >
                              🐛 Report
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

        </div>
      </main>
    </div>
  );
}
