'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { feedbackAPI } from '@/lib/api';

interface AdminFeedback {
  id: string;
  user_email?: string;
  username?: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  page_url?: string;
  context_json?: Record<string, any>;
  status: string;
  admin_note?: string;
  created_at: string;
}

export default function AdminFeedbackPage() {
  const router = useRouter();
  const [items, setItems] = useState<AdminFeedback[]>([]);
  const [filterStatus, setFilterStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState('');

  // Dynamic runtime config state
  const [banner, setBanner] = useState('');
  const [bannerType, setBannerType] = useState<'info' | 'success' | 'warning'>('info');
  const [maintenanceMode, setMaintenanceMode] = useState(false);
  const [autoApplyEnabled, setAutoApplyEnabled] = useState(true);
  const [portalMapJson, setPortalMapJson] = useState('{}');
  const [savingCfg, setSavingCfg] = useState(false);

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (!user.id) { router.push('/login'); return; }
    if (user.role !== 'admin' && user.role !== 'moderator') { router.push('/agent'); return; }
    loadAll();
  }, [filterStatus]);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [fbResp, cfgResp] = await Promise.all([
        feedbackAPI.adminList(filterStatus ? { status: filterStatus } : {}),
        feedbackAPI.adminGetConfig(),
      ]);
      setItems(fbResp.data.items || []);
      const cfg = cfgResp.data || {};
      setBanner(cfg.announcement_banner || '');
      setBannerType(cfg.announcement_type || 'info');
      setMaintenanceMode(!!cfg.maintenance_mode);
      setAutoApplyEnabled(cfg.auto_apply_enabled ?? true);
      setPortalMapJson(JSON.stringify(cfg.extra_portal_search_map || {}, null, 2));
    } catch {} finally {
      setLoading(false);
    }
  };

  const handleUpdateStatus = async (id: string, status: string) => {
    try {
      await feedbackAPI.adminUpdate(id, { status, admin_note: noteDrafts[id] });
      setMsg(`Updated ticket status to ${status}`);
      loadAll();
    } catch {}
  };

  const handleSaveConfig = async () => {
    setSavingCfg(true);
    setMsg('');
    try {
      let parsedMap = {};
      try {
        parsedMap = JSON.parse(portalMapJson || '{}');
      } catch {
        setMsg('❌ Extra Portal Search Map must be valid JSON');
        setSavingCfg(false);
        return;
      }
      await feedbackAPI.adminUpdateConfig({
        announcement_banner: banner,
        announcement_type: bannerType,
        maintenance_mode: maintenanceMode,
        auto_apply_enabled: autoApplyEnabled,
        extra_portal_search_map: parsedMap,
      });
      setMsg('✅ Live runtime config updated — changes are now active for all users!');
    } catch {
      setMsg('❌ Failed to save runtime config');
    } finally {
      setSavingCfg(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', padding: '2rem 1.5rem' }}>
      <div style={{ maxWidth: '1000px', margin: '0 auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <Link href="/admin" className="btn btn-ghost btn-sm">← Admin</Link>
            <h1 style={{ fontSize: '1.35rem', fontWeight: '800' }}>💬 Live Feedback & Dynamic Hotfixes</h1>
          </div>
          <select className="input" value={filterStatus} onChange={e => setFilterStatus(e.target.value)} style={{ width: '160px' }}>
            <option value="">All Tickets</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="fixed">Fixed</option>
            <option value="wont_fix">Won&apos;t Fix</option>
          </select>
        </div>

        {msg && (
          <div className="glass-card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', fontSize: '0.875rem' }}>
            {msg}
          </div>
        )}

        {/* Live Runtime Controls (Zero-Redeploy Hotfixes) */}
        <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.75rem' }}>
          <h2 style={{ fontSize: '1.05rem', fontWeight: '700', marginBottom: '0.5rem' }}>
            ⚡ Live Dynamic Controls (Instant Update — No Redeploy Needed)
          </h2>
          <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
            Post live announcements/fix notices, pause auto-apply during an incident, or add new job portal URL rules on the fly.
          </p>

          <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '0.75rem', marginBottom: '0.85rem' }}>
            <div>
              <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                Live Announcement Banner (shown to all users)
              </label>
              <input
                className="input"
                placeholder="e.g., ✅ Fixed Workday upload bug — try applying again!"
                value={banner}
                onChange={e => setBanner(e.target.value)}
                style={{ width: '100%' }}
              />
            </div>
            <div>
              <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                Banner Style
              </label>
              <select className="input" value={bannerType} onChange={e => setBannerType(e.target.value as any)} style={{ width: '100%' }}>
                <option value="info">ℹ️ Info (Blue)</option>
                <option value="success">✅ Fix Released (Green)</option>
                <option value="warning">⚠️ Warning (Amber)</option>
              </select>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', marginBottom: '0.85rem', fontSize: '0.8125rem' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
              <input type="checkbox" checked={autoApplyEnabled} onChange={e => setAutoApplyEnabled(e.target.checked)} />
              Auto-Apply Scheduler Enabled
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer' }}>
              <input type="checkbox" checked={maintenanceMode} onChange={e => setMaintenanceMode(e.target.checked)} />
              Maintenance Mode (pauses automated applies + warns users)
            </label>
          </div>

          <div style={{ marginBottom: '0.85rem' }}>
            <label style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', display: 'block', marginBottom: '0.25rem' }}>
              Dynamic Portal Search Rules JSON (hotfix missing domains without redeploying)
            </label>
            <textarea
              className="input"
              rows={3}
              value={portalMapJson}
              onChange={e => setPortalMapJson(e.target.value)}
              style={{ width: '100%', fontFamily: 'monospace', fontSize: '0.75rem' }}
            />
          </div>

          <button className="btn btn-primary btn-sm" onClick={handleSaveConfig} disabled={savingCfg}>
            {savingCfg ? 'Saving...' : '🚀 Push Live Config'}
          </button>
        </div>

        {/* User Bug Reports List */}
        <h2 style={{ fontSize: '1.05rem', fontWeight: '700', marginBottom: '0.85rem' }}>
          🐛 User Bug Reports & Feedback ({items.length})
        </h2>

        {loading ? (
          <div className="glass-card" style={{ padding: '2rem', textAlign: 'center' }}>Loading...</div>
        ) : items.length === 0 ? (
          <div className="glass-card" style={{ padding: '2rem', textAlign: 'center', color: 'var(--color-text-secondary)' }}>
            No feedback reports matching this filter.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {items.map(item => (
              <div key={item.id} className="glass-card" style={{ padding: '1.25rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.75rem', marginBottom: '0.5rem' }}>
                  <div>
                    <div style={{ fontWeight: '700', fontSize: '1rem' }}>{item.title}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                      {item.user_email || item.username || 'guest'} · {item.category} · severity: {item.severity} · {new Date(item.created_at).toLocaleString()}
                    </div>
                  </div>
                  <span className="badge badge-purple">{item.status}</span>
                </div>

                <p style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)', whiteSpace: 'pre-wrap', marginBottom: '0.5rem' }}>
                  {item.description}
                </p>

                {item.page_url && (
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginBottom: '0.5rem' }}>
                    Page: <code>{item.page_url}</code>
                  </div>
                )}

                <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap', marginTop: '0.75rem' }}>
                  <input
                    className="input"
                    placeholder={item.admin_note || 'Reply / fix explanation shown to user...'}
                    value={noteDrafts[item.id] ?? (item.admin_note || '')}
                    onChange={e => setNoteDrafts(prev => ({ ...prev, [item.id]: e.target.value }))}
                    style={{ flex: 1, minWidth: '220px', fontSize: '0.8125rem' }}
                  />
                  <button className="btn btn-sm" onClick={() => handleUpdateStatus(item.id, 'investigating')}>🔍 Investigating</button>
                  <button className="btn btn-primary btn-sm" onClick={() => handleUpdateStatus(item.id, 'fixed')}>✅ Mark Fixed</button>
                  <button className="btn btn-ghost btn-sm" onClick={() => handleUpdateStatus(item.id, 'wont_fix')}>Close</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
