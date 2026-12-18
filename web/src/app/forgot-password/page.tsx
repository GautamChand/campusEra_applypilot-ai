'use client';

import { useState, useEffect, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { authAPI } from '@/lib/api';

export default function ForgotPasswordPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const tok = params.get('reset_token') || params.get('token');
    if (tok) setResetToken(tok);
  }, []);

  const handleRequestReset = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    setLoading(true);
    try {
      const { data } = await authAPI.forgotPassword(email.trim());
      setMessage(data?.message || 'If your email exists, a reset link has been sent.');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to request password reset.');
    } finally {
      setLoading(false);
    }
  };

  const handleCompleteReset = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    setLoading(true);
    try {
      await authAPI.resetPassword({ token: resetToken, new_password: newPassword });
      setMessage('Password updated! Redirecting to Sign In...');
      setTimeout(() => router.push('/login'), 1200);
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Invalid or expired reset token.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem' }}>
      <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '420px', padding: '2.25rem' }}>
        <div style={{ textAlign: 'center', marginBottom: '1.5rem' }}>
          <div style={{
            width: '44px', height: '44px', borderRadius: '12px',
            background: 'var(--color-accent-primary)', color: '#fff',
            display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
            fontWeight: '800', fontSize: '1.25rem', marginBottom: '0.75rem',
          }}>C</div>
          <h1 style={{ fontSize: '1.4rem', fontWeight: '800', marginBottom: '0.25rem' }}>
            {resetToken ? 'Set New Password' : 'Reset Password'}
          </h1>
          <p style={{ fontSize: '0.85rem', color: 'var(--color-text-secondary)' }}>
            {resetToken ? 'Enter your new password below' : 'Enter your registered Gmail, Outlook, or College Email'}
          </p>
        </div>

        {error && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: 'rgba(220, 38, 38, 0.08)', border: '1px solid rgba(220, 38, 38, 0.25)',
            color: 'var(--color-accent-red)', fontSize: '0.8125rem', marginBottom: '1rem',
          }}>{error}</div>
        )}
        {message && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: '#ECFDF5', border: '1px solid #A7F3D0',
            color: '#047857', fontSize: '0.8125rem', marginBottom: '1rem',
          }}>{message}</div>
        )}

        {!resetToken ? (
          <form onSubmit={handleRequestReset} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div>
              <label className="input-label">Email Address</label>
              <input className="input" type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@gmail.com" required />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%' }}>
              {loading ? 'Sending...' : 'Send Reset Link'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleCompleteReset} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div>
              <label className="input-label">New Password (8+ chars, upper + lower + number)</label>
              <input className="input" type="password" value={newPassword} onChange={e => setNewPassword(e.target.value)} minLength={8} required />
            </div>
            <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%' }}>
              {loading ? 'Updating...' : 'Update Password'}
            </button>
          </form>
        )}

        <p style={{ textAlign: 'center', marginTop: '1.25rem', fontSize: '0.85rem' }}>
          <Link href="/login" style={{ color: 'var(--color-accent-blue)', fontWeight: '600' }}>← Back to Sign In</Link>
        </p>
      </div>
    </div>
  );
}
