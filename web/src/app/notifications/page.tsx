'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { notificationsAPI } from '@/lib/api';

interface Notification {
  id: string;
  actor_id?: string;
  actor_username?: string;
  actor_avatar?: string;
  type: string;
  entity_id?: string;
  entity_type?: string;
  message?: string;
  is_read: boolean;
  created_at: string;
}

const NOTIF_ICONS: Record<string, string> = {
  like: '❤️',
  comment: '💬',
  follow: '👤',
  mention: '@',
  message: '✉️',
  system: '🔔',
};

export default function NotificationsPage() {
  const router = useRouter();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [unreadCount, setUnreadCount] = useState(0);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const user = localStorage.getItem('ht_user');
    if (!user) { router.push('/login'); return; }
    loadNotifications();
  }, [page]);

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const { data } = await notificationsAPI.list(page);
      setNotifications(data.notifications);
      setUnreadCount(data.unread_count);
      setTotal(data.total);
    } catch (err) {
      console.error('Failed to load notifications:', err);
    } finally {
      setLoading(false);
    }
  };

  const markRead = async (id: string) => {
    try {
      await notificationsAPI.markRead(id);
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n));
      setUnreadCount(prev => Math.max(0, prev - 1));
    } catch { /* ignore */ }
  };

  const markAllRead = async () => {
    try {
      await notificationsAPI.markAllRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch { /* ignore */ }
  };

  const handleNotificationClick = (notif: Notification) => {
    if (!notif.is_read) markRead(notif.id);
    if (notif.entity_type === 'post' && notif.entity_id) {
      router.push(`/feed`); // Could deep-link to post
    } else if (notif.entity_type === 'user' && notif.entity_id) {
      router.push(`/profile/${notif.entity_id}`);
    } else if (notif.type === 'follow' && notif.actor_id) {
      router.push(`/profile/${notif.actor_id}`);
    }
  };

  const formatTimeAgo = (dateStr: string) => {
    const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
    if (seconds < 604800) return `${Math.floor(seconds / 86400)}d ago`;
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Top Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: '56px', maxWidth: '600px', margin: '0 auto', padding: '0 1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <button onClick={() => router.back()} className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</button>
            <h1 style={{ fontSize: '1.125rem', fontWeight: '700' }}>Notifications</h1>
            {unreadCount > 0 && (
              <span className="badge badge-blue">{unreadCount} new</span>
            )}
          </div>
          {unreadCount > 0 && (
            <button onClick={markAllRead} className="btn btn-ghost btn-sm" style={{ color: 'var(--color-accent-blue)', fontSize: '0.8125rem' }}>
              Mark all read
            </button>
          )}
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '600px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {loading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            {[1, 2, 3, 4, 5].map(i => (
              <div key={i} className="glass-card" style={{ padding: '1rem', display: 'flex', gap: '0.75rem' }}>
                <div className="skeleton" style={{ width: '40px', height: '40px', borderRadius: '50%', flexShrink: 0 }} />
                <div style={{ flex: 1 }}>
                  <div className="skeleton" style={{ width: '80%', height: '14px', marginBottom: '6px' }} />
                  <div className="skeleton" style={{ width: '50%', height: '12px' }} />
                </div>
              </div>
            ))}
          </div>
        ) : notifications.length === 0 ? (
          <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
            <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔔</div>
            <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>No notifications yet</h3>
            <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>When people interact with your content, you&apos;ll see it here</p>
          </div>
        ) : (
          <>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.375rem' }}>
              {notifications.map((notif, i) => (
                <button
                  key={notif.id}
                  onClick={() => handleNotificationClick(notif)}
                  style={{
                    width: '100%', display: 'flex', gap: '0.75rem', padding: '0.875rem 1rem',
                    alignItems: 'flex-start',
                    background: notif.is_read ? 'var(--glass-bg)' : 'rgba(59, 130, 246, 0.06)',
                    border: `1px solid ${notif.is_read ? 'var(--glass-border)' : 'rgba(59, 130, 246, 0.12)'}`,
                    borderRadius: 'var(--radius-md)', cursor: 'pointer',
                    textAlign: 'left', color: 'var(--color-text-primary)',
                    fontFamily: 'var(--font-family)',
                    animation: `fadeIn 0.3s ease-out ${i * 0.03}s both`,
                    transition: 'all var(--transition-fast)',
                  }}
                >
                  {/* Icon */}
                  <div style={{
                    width: '40px', height: '40px', borderRadius: '50%', flexShrink: 0,
                    background: 'var(--gradient-card)', display: 'flex',
                    alignItems: 'center', justifyContent: 'center', fontSize: '1.125rem',
                  }}>
                    {NOTIF_ICONS[notif.type] || '🔔'}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <p style={{
                      fontSize: '0.875rem', lineHeight: '1.5', margin: 0,
                      fontWeight: notif.is_read ? '400' : '500',
                    }}>
                      {notif.message || `${notif.actor_username} ${notif.type}`}
                    </p>
                    <span style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                      {formatTimeAgo(notif.created_at)}
                    </span>
                  </div>
                  {!notif.is_read && (
                    <div style={{
                      width: '8px', height: '8px', borderRadius: '50%',
                      background: 'var(--color-accent-blue)', flexShrink: 0, marginTop: '6px',
                    }} />
                  )}
                </button>
              ))}
            </div>

            {/* Pagination */}
            {total > 20 && (
              <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginTop: '1.5rem' }}>
                <button onClick={() => setPage(p => Math.max(1, p - 1))} className="btn btn-secondary btn-sm" disabled={page === 1}>Previous</button>
                <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', alignSelf: 'center' }}>Page {page}</span>
                <button onClick={() => setPage(p => p + 1)} className="btn btn-secondary btn-sm" disabled={page * 20 >= total}>Next</button>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
