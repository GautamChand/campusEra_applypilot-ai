'use client';

import { useState, useEffect, FormEvent } from 'react';
import { feedbackAPI, getAccessToken } from '@/lib/api';

interface FeedbackItem {
  id: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  status: string;
  admin_note?: string;
  created_at: string;
}

interface PublicRuntimeConfig {
  announcement_banner: string;
  announcement_type: 'info' | 'success' | 'warning';
  maintenance_mode: boolean;
  auto_apply_enabled: boolean;
}

export default function FeedbackWidget() {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<'submit' | 'mine'>('submit');
  const [runtimeConfig, setRuntimeConfig] = useState<PublicRuntimeConfig | null>(null);
  const [bannerDismissed, setBannerDismissed] = useState(false);

  const [category, setCategory] = useState('bug');
  const [severity, setSeverity] = useState('medium');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [contextJson, setContextJson] = useState<Record<string, any>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState('');
  const [submitErr, setSubmitErr] = useState('');
  const [myItems, setMyItems] = useState<FeedbackItem[]>([]);
  const [isLoggedIn, setIsLoggedIn] = useState(false);

  useEffect(() => {
    setIsLoggedIn(!!getAccessToken());
    loadPublicConfig();

    const handleOpenEvent = (ev: Event) => {
      const detail = (ev as CustomEvent).detail || {};
      if (detail.category) setCategory(detail.category);
      if (detail.severity) setSeverity(detail.severity);
      if (detail.title) setTitle(detail.title);
      if (detail.description) setDescription(detail.description);
      if (detail.context_json) setContextJson(detail.context_json);
      setTab('submit');
      setSubmitMsg('');
      setSubmitErr('');
      setOpen(true);
    };

    window.addEventListener('open-feedback-modal', handleOpenEvent);
    return () => window.removeEventListener('open-feedback-modal', handleOpenEvent);
  }, []);

  const loadPublicConfig = async () => {
    try {
      const { data } = await feedbackAPI.getPublicConfig();
      setRuntimeConfig(data);
    } catch {}
  };

  const loadMyFeedback = async () => {
    if (!getAccessToken()) return;
    try {
      const { data } = await feedbackAPI.getMine();
      setMyItems(data.items || []);
    } catch {}
  };

  const handleOpen = () => {
    setIsLoggedIn(!!getAccessToken());
    setOpen(true);
    if (getAccessToken()) loadMyFeedback();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitErr('');
    setSubmitMsg('');
    try {
      const { data } = await feedbackAPI.submit({
        category,
        severity,
        title,
        description,
        page_url: typeof window !== 'undefined' ? window.location.href : '',
        context_json: contextJson,
      });
      setSubmitMsg(data.message || 'Feedback submitted!');
      setTitle('');
      setDescription('');
      setContextJson({});
      if (getAccessToken()) loadMyFeedback();
    } catch (err: any) {
      setSubmitErr(err.response?.data?.detail || 'Failed to submit feedback.');
    } finally {
      setSubmitting(false);
    }
  };

  const statusColor = (st: string) => {
    if (st === 'fixed') return '#22c55e';
    if (st === 'investigating') return '#f59e0b';
    if (st === 'wont_fix') return '#6b7280';
    return '#3b82f6';
  };

  const bannerColors: Record<string, { bg: string; border: string; text: string }> = {
    success: { bg: 'rgba(34,197,94,0.14)', border: 'rgba(34,197,94,0.4)', text: '#4ade80' },
    warning: { bg: 'rgba(245,158,11,0.15)', border: 'rgba(245,158,11,0.45)', text: '#fbbf24' },
    info: { bg: 'rgba(59,130,246,0.14)', border: 'rgba(59,130,246,0.4)', text: '#60a5fa' },
  };

  const activeBannerText = runtimeConfig?.maintenance_mode
    ? '🛠️ Maintenance notice: Automated applications are temporarily paused while we deploy a fix. Manual browsing remains available.'
    : runtimeConfig?.announcement_banner;

  const activeBannerStyle = runtimeConfig?.maintenance_mode
    ? bannerColors.warning
    : bannerColors[runtimeConfig?.announcement_type || 'info'] || bannerColors.info;

  return (
    <>
      {/* Live Dynamic Announcement / Maintenance Banner */}
      {activeBannerText && !bannerDismissed && (
        <div style={{
          position: 'fixed', bottom: '74px', right: '20px', zIndex: 90,
          maxWidth: '380px', padding: '0.75rem 1rem', borderRadius: '12px',
          background: activeBannerStyle.bg, border: `1px solid ${activeBannerStyle.border}`,
          color: activeBannerStyle.text, backdropFilter: 'blur(12px)',
          fontSize: '0.8125rem', lineHeight: '1.4', boxShadow: '0 8px 25px rgba(0,0,0,0.35)',
          display: 'flex', gap: '0.5rem', alignItems: 'flex-start',
        }}>
          <div style={{ flex: 1 }}>{activeBannerText}</div>
          <button
            onClick={() => setBannerDismissed(true)}
            style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', fontSize: '0.875rem' }}
            aria-label="Dismiss notice"
          >
            ✕
          </button>
        </div>
      )}

      {/* Floating Feedback Button */}
      <button
        onClick={handleOpen}
        style={{
          position: 'fixed', bottom: '20px', right: '20px', zIndex: 95,
          padding: '0.65rem 1rem', borderRadius: '9999px',
          background: 'linear-gradient(135deg, #3b82f6, #8b5cf6)',
          color: '#fff', border: 'none', cursor: 'pointer',
          fontWeight: '700', fontSize: '0.8125rem',
          boxShadow: '0 6px 20px rgba(59,130,246,0.4)',
          display: 'flex', alignItems: 'center', gap: '0.4rem',
        }}
      >
        💬 Bug / Feedback
      </button>

      {/* Feedback Modal */}
      {open && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 120,
          background: 'rgba(2, 6, 23, 0.75)', backdropFilter: 'blur(6px)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem',
        }}>
          <div className="glass-card" style={{ width: '100%', maxWidth: '520px', padding: '1.5rem', maxHeight: '88vh', overflowY: 'auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '800' }}>💬 Live Feedback & Bug Reporter</h3>
              <button onClick={() => setOpen(false)} style={{ background: 'none', border: 'none', color: 'var(--color-text-muted)', fontSize: '1.125rem', cursor: 'pointer' }}>✕</button>
            </div>

            <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem' }}>
              <button
                className="btn btn-sm"
                onClick={() => setTab('submit')}
                style={{
                  background: tab === 'submit' ? 'var(--gradient-primary)' : 'transparent',
                  border: tab === 'submit' ? 'none' : '1px solid var(--glass-border)',
                  color: tab === 'submit' ? '#fff' : 'var(--color-text-secondary)',
                }}
              >
                🐛 Report Issue
              </button>
              {isLoggedIn && (
                <button
                  className="btn btn-sm"
                  onClick={() => { setTab('mine'); loadMyFeedback(); }}
                  style={{
                    background: tab === 'mine' ? 'var(--gradient-primary)' : 'transparent',
                    border: tab === 'mine' ? 'none' : '1px solid var(--glass-border)',
                    color: tab === 'mine' ? '#fff' : 'var(--color-text-secondary)',
                  }}
                >
                  📋 My Reports ({myItems.length})
                </button>
              )}
            </div>

            {tab === 'submit' ? (
              <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                {submitErr && (
                  <div style={{ padding: '0.65rem', borderRadius: '8px', background: 'rgba(239,68,68,0.12)', color: '#f87171', fontSize: '0.8125rem' }}>
                    {submitErr}
                  </div>
                )}
                {submitMsg && (
                  <div style={{ padding: '0.65rem', borderRadius: '8px', background: 'rgba(34,197,94,0.12)', color: '#4ade80', fontSize: '0.8125rem' }}>
                    ✅ {submitMsg}
                  </div>
                )}

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Category</label>
                    <select className="input" value={category} onChange={e => setCategory(e.target.value)} style={{ width: '100%' }}>
                      <option value="bug">🐛 App Bug</option>
                      <option value="portal_issue">🌐 Job Portal Failed</option>
                      <option value="feature">✨ Feature Request</option>
                      <option value="ui">🎨 UI / Mobile Issue</option>
                    </select>
                  </div>
                  <div>
                    <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Severity</label>
                    <select className="input" value={severity} onChange={e => setSeverity(e.target.value)} style={{ width: '100%' }}>
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="critical">Critical (Blocking)</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Summary</label>
                  <input
                    className="input"
                    required
                    minLength={3}
                    placeholder="e.g., Workday apply got stuck on Resume step"
                    value={title}
                    onChange={e => setTitle(e.target.value)}
                    style={{ width: '100%' }}
                  />
                </div>

                <div>
                  <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>Details</label>
                  <textarea
                    className="input"
                    required
                    minLength={5}
                    rows={4}
                    placeholder="Describe what happened, which portal/mode you used, and what you expected..."
                    value={description}
                    onChange={e => setDescription(e.target.value)}
                    style={{ width: '100%' }}
                  />
                </div>

                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? 'Sending...' : '🚀 Send Report'}
                </button>
              </form>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                {myItems.length === 0 ? (
                  <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', textAlign: 'center', padding: '1.5rem 0' }}>
                    No bug reports submitted yet.
                  </p>
                ) : (
                  myItems.map(item => (
                    <div key={item.id} style={{ padding: '0.85rem', borderRadius: '10px', background: 'rgba(255,255,255,0.03)', border: '1px solid var(--glass-border)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', marginBottom: '0.3rem' }}>
                        <strong style={{ fontSize: '0.875rem' }}>{item.title}</strong>
                        <span style={{ fontSize: '0.6875rem', fontWeight: '700', padding: '0.15rem 0.5rem', borderRadius: '9999px', background: `${statusColor(item.status)}22`, color: statusColor(item.status), textTransform: 'uppercase' }}>
                          {item.status.replace('_', ' ')}
                        </span>
                      </div>
                      <p style={{ fontSize: '0.75rem', color: 'var(--color-text-secondary)', marginBottom: '0.35rem' }}>{item.description}</p>
                      {item.admin_note && (
                        <div style={{ fontSize: '0.75rem', color: '#4ade80', background: 'rgba(34,197,94,0.08)', padding: '0.45rem 0.6rem', borderRadius: '6px' }}>
                          <strong>Team Reply:</strong> {item.admin_note}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
