'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { adminAPI } from '@/lib/api';

interface DashboardStats {
  total_users: number;
  active_users: number;
  total_posts: number;
  total_reports: number;
  pending_reports: number;
  moderation_actions: number;
}

export default function AdminDashboard() {
  const router = useRouter();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (!user.id) { router.push('/login'); return; }
    if (user.role !== 'admin' && user.role !== 'moderator') {
      router.push('/agent');
      return;
    }
    loadStats();
  }, []);

  const loadStats = async () => {
    try {
      const { data } = await adminAPI.getStats();
      setStats(data);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  };

  const statCards = stats ? [
    { label: 'Total Users', value: stats.total_users, icon: '👥', color: 'var(--color-accent-blue)', bg: 'rgba(59,130,246,0.08)' },
    { label: 'Active Users', value: stats.active_users, icon: '✅', color: 'var(--color-accent-emerald)', bg: 'rgba(16,185,129,0.08)' },
    { label: 'Total Posts', value: stats.total_posts, icon: '📝', color: 'var(--color-accent-purple)', bg: 'rgba(139,92,246,0.08)' },
    { label: 'Total Reports', value: stats.total_reports, icon: '🚩', color: 'var(--color-accent-amber)', bg: 'rgba(245,158,11,0.08)' },
    { label: 'Pending Reports', value: stats.pending_reports, icon: '⏳', color: 'var(--color-accent-red)', bg: 'rgba(239,68,68,0.08)' },
    { label: 'Moderation Actions', value: stats.moderation_actions, icon: '🛡️', color: 'var(--color-accent-pink)', bg: 'rgba(236,72,153,0.08)' },
  ] : [];

  const navLinks = [
    { label: 'Live Feedback & Hotfixes', href: '/admin/feedback', icon: '💬', desc: 'Triage user bug reports and push live fixes/banners' },
    { label: 'Users', href: '/admin/users', icon: '👥', desc: 'Manage user accounts and roles' },
    { label: 'Reports', href: '/admin/reports', icon: '🚩', desc: 'Review and resolve reports' },
    { label: 'Moderation', href: '/admin/moderation', icon: '🛡️', desc: 'View AI moderation logs' },
  ];

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Ambient orbs */}
      <div style={{ position: 'fixed', inset: 0, pointerEvents: 'none', zIndex: 0 }}>
        <div style={{ position: 'absolute', top: '10%', right: '10%', width: '400px', height: '400px', borderRadius: '50%', background: 'radial-gradient(circle, rgba(59,130,246,0.04) 0%, transparent 70%)' }} />
        <div style={{ position: 'absolute', bottom: '10%', left: '10%', width: '350px', height: '350px', borderRadius: '50%', background: 'radial-gradient(circle, rgba(139,92,246,0.04) 0%, transparent 70%)' }} />
      </div>

      {/* Top Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'var(--navbar-bg)', backdropFilter: 'blur(12px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: '56px', maxWidth: '1000px', margin: '0 auto', padding: '0 1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <Link href="/agent" className="btn btn-ghost btn-sm" style={{ fontSize: '0.9rem' }}>← Job Agent</Link>
            <div>
              <h1 style={{ fontSize: '1.125rem', fontWeight: '800' }}>Admin Dashboard</h1>
              <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)' }}>CampusEra · ApplyPilot Administration</div>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Link href="/resume" className="btn btn-secondary btn-sm">Resumes</Link>
            <span className="badge badge-red">Admin</span>
          </div>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '1000px', margin: '0 auto', padding: '72px 1.5rem 2rem', position: 'relative', zIndex: 1 }}>
        {error && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.2)',
            color: 'var(--color-accent-red)', fontSize: '0.8125rem', marginBottom: '1.25rem',
          }}>
            {error}
          </div>
        )}

        {/* Stats Grid */}
        <div style={{
          display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
          gap: '1rem', marginBottom: '2rem',
        }}>
          {loading ? (
            [1, 2, 3, 4, 5, 6].map(i => (
              <div key={i} className="glass-card" style={{ padding: '1.25rem' }}>
                <div className="skeleton" style={{ width: '36px', height: '36px', borderRadius: 'var(--radius-sm)', marginBottom: '0.75rem' }} />
                <div className="skeleton" style={{ width: '50px', height: '24px', marginBottom: '4px' }} />
                <div className="skeleton" style={{ width: '90px', height: '12px' }} />
              </div>
            ))
          ) : (
            statCards.map((card, i) => (
              <div key={card.label} className="glass-card" style={{
                padding: '1.25rem', animation: `slideUp 0.4s ease-out ${i * 0.05}s both`,
              }}>
                <div style={{
                  width: '40px', height: '40px', borderRadius: 'var(--radius-sm)',
                  background: card.bg, display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: '1.25rem', marginBottom: '0.75rem',
                }}>
                  {card.icon}
                </div>
                <div style={{ fontSize: '1.75rem', fontWeight: '800', color: card.color, lineHeight: 1.1 }}>
                  {card.value.toLocaleString()}
                </div>
                <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                  {card.label}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Quick Navigation */}
        <h2 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '1rem' }}>Management</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem' }}>
          {navLinks.map((link, i) => (
            <Link key={link.href} href={link.href} className="glass-card" style={{
              padding: '1.5rem', textDecoration: 'none', color: 'inherit',
              display: 'flex', alignItems: 'center', gap: '1rem',
              animation: `fadeIn 0.4s ease-out ${0.3 + i * 0.1}s both`,
            }}>
              <div style={{
                width: '48px', height: '48px', borderRadius: 'var(--radius-md)',
                background: 'var(--gradient-card)', display: 'flex',
                alignItems: 'center', justifyContent: 'center', fontSize: '1.5rem', flexShrink: 0,
              }}>
                {link.icon}
              </div>
              <div>
                <div style={{ fontWeight: '700', fontSize: '1rem', marginBottom: '2px' }}>{link.label}</div>
                <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>{link.desc}</div>
              </div>
              <div style={{ marginLeft: 'auto', color: 'var(--color-text-muted)', fontSize: '1.25rem' }}>→</div>
            </Link>
          ))}
        </div>
      </main>
    </div>
  );
}
