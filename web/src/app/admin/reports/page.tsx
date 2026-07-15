'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { adminAPI } from '@/lib/api';

interface Report {
  id: string;
  reporter_id?: string;
  reporter_username?: string;
  reported_type: string;
  reported_id: string;
  reason: string;
  details?: string;
  status: string;
  reviewed_by?: string;
  resolution_note?: string;
  created_at: string;
}

export default function AdminReportsPage() {
  const router = useRouter();
  const [reports, setReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [resolvingReport, setResolvingReport] = useState<Report | null>(null);
  const [resolution, setResolution] = useState('');
  const [resolveStatus, setResolveStatus] = useState('resolved');

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (user.role !== 'admin' && user.role !== 'moderator') { router.push('/feed'); return; }
    loadReports();
  }, [page, statusFilter]);

  const loadReports = async () => {
    setLoading(true);
    try {
      const { data } = await adminAPI.listReports(page, statusFilter || undefined);
      setReports(data.reports);
      setTotal(data.total);
    } catch (err) {
      console.error('Failed to load reports:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleResolve = async () => {
    if (!resolvingReport) return;
    try {
      await adminAPI.resolveReport(resolvingReport.id, {
        status: resolveStatus,
        resolution_note: resolution || undefined,
      });
      setResolvingReport(null);
      setResolution('');
      loadReports();
    } catch (err) {
      console.error('Failed to resolve report:', err);
    }
  };

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  const statusColors: Record<string, string> = {
    pending: 'badge-amber', resolved: 'badge-green', dismissed: 'badge-blue',
  };
  const typeIcons: Record<string, string> = {
    user: '👤', post: '📝', comment: '💬', message: '✉️',
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', height: '56px', maxWidth: '900px', margin: '0 auto', padding: '0 1.5rem' }}>
          <Link href="/admin" className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</Link>
          <h1 style={{ fontSize: '1.125rem', fontWeight: '700', flex: 1 }}>Reports</h1>
          <span className="badge badge-amber">{total} total</span>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '900px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Filters */}
        <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.25rem', flexWrap: 'wrap' }}>
          {['', 'pending', 'resolved', 'dismissed'].map(status => (
            <button
              key={status}
              onClick={() => { setStatusFilter(status); setPage(1); }}
              className={`btn btn-sm ${statusFilter === status ? 'btn-primary' : 'btn-secondary'}`}
            >
              {status || 'All'}
            </button>
          ))}
        </div>

        {/* Reports List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {loading ? (
            [1, 2, 3, 4].map(i => (
              <div key={i} className="glass-card" style={{ padding: '1.25rem' }}>
                <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '0.75rem' }}>
                  <div className="skeleton" style={{ width: '36px', height: '36px', borderRadius: 'var(--radius-sm)' }} />
                  <div style={{ flex: 1 }}>
                    <div className="skeleton" style={{ width: '200px', height: '14px', marginBottom: '4px' }} />
                    <div className="skeleton" style={{ width: '120px', height: '12px' }} />
                  </div>
                </div>
                <div className="skeleton" style={{ width: '100%', height: '40px', borderRadius: 'var(--radius-sm)' }} />
              </div>
            ))
          ) : reports.length === 0 ? (
            <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>✅</div>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>No reports</h3>
              <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>
                {statusFilter ? `No ${statusFilter} reports` : 'No reports submitted yet'}
              </p>
            </div>
          ) : (
            reports.map((report, i) => (
              <div key={report.id} className="glass-card" style={{
                padding: '1.25rem', animation: `fadeIn 0.3s ease-out ${i * 0.03}s both`,
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.75rem' }}>
                  <div style={{ display: 'flex', gap: '0.625rem', alignItems: 'center' }}>
                    <div style={{
                      width: '36px', height: '36px', borderRadius: 'var(--radius-sm)',
                      background: 'var(--gradient-card)', display: 'flex',
                      alignItems: 'center', justifyContent: 'center', fontSize: '1.125rem',
                    }}>
                      {typeIcons[report.reported_type] || '🚩'}
                    </div>
                    <div>
                      <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>
                        {report.reported_type.charAt(0).toUpperCase() + report.reported_type.slice(1)} Report
                      </div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                        by @{report.reporter_username || 'anonymous'} · {formatDate(report.created_at)}
                      </div>
                    </div>
                  </div>
                  <span className={`badge ${statusColors[report.status] || 'badge-blue'}`}>{report.status}</span>
                </div>

                {/* Reason */}
                <div style={{
                  padding: '0.75rem', borderRadius: 'var(--radius-sm)',
                  background: 'rgba(0,0,0,0.15)', marginBottom: '0.75rem',
                  fontSize: '0.875rem', lineHeight: '1.5',
                }}>
                  <div style={{ fontWeight: '600', fontSize: '0.75rem', color: 'var(--color-text-muted)', marginBottom: '4px', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Reason</div>
                  {report.reason}
                  {report.details && (
                    <div style={{ marginTop: '0.5rem', fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                      {report.details}
                    </div>
                  )}
                </div>

                {/* Resolution Note */}
                {report.resolution_note && (
                  <div style={{
                    padding: '0.625rem 0.75rem', borderRadius: 'var(--radius-sm)',
                    background: 'rgba(16,185,129,0.06)', border: '1px solid rgba(16,185,129,0.12)',
                    fontSize: '0.8125rem', marginBottom: '0.75rem',
                  }}>
                    <strong>Resolution:</strong> {report.resolution_note}
                  </div>
                )}

                {/* Actions */}
                {report.status === 'pending' && (
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <button
                      onClick={() => { setResolvingReport(report); setResolveStatus('resolved'); }}
                      className="btn btn-primary btn-sm"
                    >
                      Resolve
                    </button>
                    <button
                      onClick={() => { setResolvingReport(report); setResolveStatus('dismissed'); }}
                      className="btn btn-secondary btn-sm"
                    >
                      Dismiss
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        {/* Pagination */}
        {total > 20 && (
          <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button onClick={() => setPage(p => Math.max(1, p - 1))} className="btn btn-secondary btn-sm" disabled={page === 1}>Previous</button>
            <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', alignSelf: 'center' }}>Page {page}</span>
            <button onClick={() => setPage(p => p + 1)} className="btn btn-secondary btn-sm" disabled={page * 20 >= total}>Next</button>
          </div>
        )}

        {/* Resolve Modal */}
        {resolvingReport && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem',
          }} onClick={e => { if (e.target === e.currentTarget) setResolvingReport(null); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '420px', padding: '2rem' }}>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>
                {resolveStatus === 'resolved' ? 'Resolve' : 'Dismiss'} Report
              </h3>
              <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', marginBottom: '1.25rem' }}>
                {resolvingReport.reported_type} report by @{resolvingReport.reporter_username}
              </p>
              <div>
                <label className="input-label">Resolution Note (optional)</label>
                <textarea
                  className="textarea"
                  placeholder="Add a note about how this was resolved..."
                  value={resolution}
                  onChange={e => setResolution(e.target.value)}
                  rows={3}
                />
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem', justifyContent: 'flex-end' }}>
                <button onClick={() => setResolvingReport(null)} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleResolve} className={`btn btn-sm ${resolveStatus === 'resolved' ? 'btn-primary' : 'btn-secondary'}`}>
                  {resolveStatus === 'resolved' ? 'Resolve' : 'Dismiss'}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
