'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { adminAPI } from '@/lib/api';

interface ModerationLog {
  id: string;
  post_id: string;
  action: string;
  text_score?: number;
  image_score?: number;
  details?: Record<string, any>;
  flagged_categories?: string[];
  created_at: string;
}

export default function AdminModerationPage() {
  const router = useRouter();
  const [logs, setLogs] = useState<ModerationLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (user.role !== 'admin' && user.role !== 'moderator') { router.push('/feed'); return; }
    loadLogs();
  }, [page]);

  const loadLogs = async () => {
    setLoading(true);
    try {
      const { data } = await adminAPI.getModerationLogs(page);
      setLogs(data.logs);
      setTotal(data.total);
    } catch (err) {
      console.error('Failed to load moderation logs:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  const getScoreColor = (score: number) => {
    if (score >= 0.8) return 'var(--color-accent-red)';
    if (score >= 0.5) return 'var(--color-accent-amber)';
    return 'var(--color-accent-emerald)';
  };

  const getActionBadge = (action: string) => {
    const map: Record<string, { class: string; label: string }> = {
      approved: { class: 'badge-green', label: '✓ Approved' },
      rejected: { class: 'badge-red', label: '✕ Rejected' },
      flagged_for_review: { class: 'badge-amber', label: '⚠ Flagged' },
    };
    return map[action] || { class: 'badge-blue', label: action };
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
          <h1 style={{ fontSize: '1.125rem', fontWeight: '700', flex: 1 }}>Moderation Logs</h1>
          <span className="badge badge-purple">{total} entries</span>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '900px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Info Banner */}
        <div className="glass-card" style={{
          padding: '1rem 1.25rem', marginBottom: '1.25rem',
          background: 'linear-gradient(135deg, rgba(139,92,246,0.06), rgba(59,130,246,0.06))',
          borderColor: 'rgba(139,92,246,0.15)',
        }}>
          <div style={{ display: 'flex', gap: '0.625rem', alignItems: 'center' }}>
            <span style={{ fontSize: '1.25rem' }}>🛡️</span>
            <div>
              <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>AI Content Moderation</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--color-text-secondary)' }}>
                Phase 1: Keyword-based filtering · Phase 4: Transformer-based NLP + Computer Vision
              </div>
            </div>
          </div>
        </div>

        {/* Logs List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {loading ? (
            [1, 2, 3, 4].map(i => (
              <div key={i} className="glass-card" style={{ padding: '1.25rem' }}>
                <div className="skeleton" style={{ width: '200px', height: '14px', marginBottom: '8px' }} />
                <div className="skeleton" style={{ width: '100%', height: '30px', borderRadius: 'var(--radius-sm)' }} />
              </div>
            ))
          ) : logs.length === 0 ? (
            <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🛡️</div>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>No moderation logs</h3>
              <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>
                Content moderation events will appear here
              </p>
            </div>
          ) : (
            logs.map((log, i) => {
              const actionBadge = getActionBadge(log.action);
              return (
                <div key={log.id} className="glass-card" style={{
                  padding: '1.25rem', animation: `fadeIn 0.3s ease-out ${i * 0.03}s both`,
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.75rem' }}>
                    <div>
                      <div style={{ fontWeight: '600', fontSize: '0.9375rem', marginBottom: '2px' }}>
                        Post Moderation
                      </div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                        {formatDate(log.created_at)} · Post ID: {log.post_id.slice(0, 8)}...
                      </div>
                    </div>
                    <span className={`badge ${actionBadge.class}`}>{actionBadge.label}</span>
                  </div>

                  {/* Scores */}
                  <div style={{ display: 'flex', gap: '1.5rem', marginBottom: '0.75rem' }}>
                    {log.text_score !== null && log.text_score !== undefined && (
                      <div>
                        <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '4px' }}>Text Score</div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                          <div style={{
                            width: '100px', height: '6px', borderRadius: '3px',
                            background: 'var(--color-bg-secondary)', overflow: 'hidden',
                          }}>
                            <div style={{
                              width: `${(log.text_score || 0) * 100}%`, height: '100%',
                              background: getScoreColor(log.text_score || 0), borderRadius: '3px',
                              transition: 'width 0.5s ease-out',
                            }} />
                          </div>
                          <span style={{ fontSize: '0.8125rem', fontWeight: '600', color: getScoreColor(log.text_score || 0) }}>
                            {((log.text_score || 0) * 100).toFixed(0)}%
                          </span>
                        </div>
                      </div>
                    )}
                    {log.image_score !== null && log.image_score !== undefined && (
                      <div>
                        <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '4px' }}>Image Score</div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                          <div style={{
                            width: '100px', height: '6px', borderRadius: '3px',
                            background: 'var(--color-bg-secondary)', overflow: 'hidden',
                          }}>
                            <div style={{
                              width: `${(log.image_score || 0) * 100}%`, height: '100%',
                              background: getScoreColor(log.image_score || 0), borderRadius: '3px',
                            }} />
                          </div>
                          <span style={{ fontSize: '0.8125rem', fontWeight: '600', color: getScoreColor(log.image_score || 0) }}>
                            {((log.image_score || 0) * 100).toFixed(0)}%
                          </span>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Flagged Categories */}
                  {log.flagged_categories && log.flagged_categories.length > 0 && (
                    <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap' }}>
                      {log.flagged_categories.map(cat => (
                        <span key={cat} className="badge badge-red" style={{ fontSize: '0.625rem' }}>
                          {cat}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Details */}
                  {log.details && Object.keys(log.details).length > 0 && (
                    <details style={{ marginTop: '0.75rem' }}>
                      <summary style={{
                        fontSize: '0.75rem', color: 'var(--color-text-muted)', cursor: 'pointer',
                        padding: '0.375rem 0',
                      }}>
                        View details
                      </summary>
                      <pre style={{
                        fontSize: '0.6875rem', color: 'var(--color-text-secondary)',
                        background: 'rgba(0,0,0,0.2)', padding: '0.75rem',
                        borderRadius: 'var(--radius-sm)', overflow: 'auto',
                        marginTop: '0.375rem',
                      }}>
                        {JSON.stringify(log.details, null, 2)}
                      </pre>
                    </details>
                  )}
                </div>
              );
            })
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
      </main>
    </div>
  );
}
