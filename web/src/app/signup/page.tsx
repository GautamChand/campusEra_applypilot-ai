'use client';

import { useState, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { authAPI, setTokens } from '@/lib/api';

export default function SignupPage() {
  const router = useRouter();
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    display_name: '',
    password: '',
    confirmPassword: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleChange = (field: string, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');

    if (formData.password !== formData.confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    if (formData.password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }

    setLoading(true);

    try {
      const { data } = await authAPI.signup({
        email: formData.email,
        username: formData.username,
        password: formData.password,
        display_name: formData.display_name || undefined,
      });
      setTokens(data.access_token, data.refresh_token);
      localStorage.setItem('ht_user', JSON.stringify(data.user));
      router.push('/agent');
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map((e: any) => e.msg || JSON.stringify(e)).join('. '));
      } else {
        setError('Signup failed. Please try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: 'var(--color-bg-primary)', padding: '1.5rem',
    }}>
      {/* Background orbs */}
      <div style={{ position: 'fixed', inset: 0, pointerEvents: 'none' }}>
        <div style={{
          position: 'absolute', top: '10%', left: '15%', width: '400px', height: '400px',
          borderRadius: '50%', background: 'radial-gradient(circle, rgba(139,92,246,0.06) 0%, transparent 70%)',
          animation: 'float 9s ease-in-out infinite',
        }} />
        <div style={{
          position: 'absolute', bottom: '10%', right: '15%', width: '350px', height: '350px',
          borderRadius: '50%', background: 'radial-gradient(circle, rgba(59,130,246,0.05) 0%, transparent 70%)',
          animation: 'float 11s ease-in-out infinite 2s',
        }} />
      </div>

      <div className="glass-card animate-fade-in" style={{
        width: '100%', maxWidth: '420px', padding: '2.5rem',
        position: 'relative', zIndex: 1,
      }}>
        {/* Logo */}
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <div style={{
            width: '48px', height: '48px', borderRadius: '14px',
            background: 'var(--gradient-secondary)', display: 'inline-flex',
            alignItems: 'center', justifyContent: 'center',
            fontSize: '1.375rem', fontWeight: '800', color: 'white',
            marginBottom: '1rem',
          }}>
            H
          </div>
          <h1 style={{ fontSize: '1.5rem', fontWeight: '800', marginBottom: '0.375rem' }}>
            Join Hill Talks
          </h1>
          <p style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)' }}>
            Create your free AI Job Agent account
          </p>
        </div>

        {error && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.2)',
            color: 'var(--color-accent-red)', fontSize: '0.8125rem',
            marginBottom: '1.25rem',
          }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div>
            <label className="input-label" htmlFor="signup-display-name">Display Name</label>
            <input
              id="signup-display-name"
              className="input"
              type="text"
              placeholder="Your name"
              value={formData.display_name}
              onChange={(e) => handleChange('display_name', e.target.value)}
            />
          </div>

          <div>
            <label className="input-label" htmlFor="signup-username">Username</label>
            <input
              id="signup-username"
              className="input"
              type="text"
              placeholder="username"
              value={formData.username}
              onChange={(e) => handleChange('username', e.target.value)}
              required
              pattern="[a-zA-Z0-9_]+"
              minLength={3}
            />
          </div>

          <div>
            <label className="input-label" htmlFor="signup-email">College Email</label>
            <input
              id="signup-email"
              className="input"
              type="email"
              placeholder="you@graphicera.edu.in"
              value={formData.email}
              onChange={(e) => handleChange('email', e.target.value)}
              required
            />
          </div>

          <div>
            <label className="input-label" htmlFor="signup-password">Password</label>
            <input
              id="signup-password"
              className="input"
              type="password"
              placeholder="Min. 8 characters"
              value={formData.password}
              onChange={(e) => handleChange('password', e.target.value)}
              required
              minLength={8}
            />
          </div>

          <div>
            <label className="input-label" htmlFor="signup-confirm-password">Confirm Password</label>
            <input
              id="signup-confirm-password"
              className="input"
              type="password"
              placeholder="Re-enter password"
              value={formData.confirmPassword}
              onChange={(e) => handleChange('confirmPassword', e.target.value)}
              required
            />
          </div>

          <button type="submit" className="btn btn-primary btn-lg w-full" disabled={loading} style={{
            width: '100%', padding: '0.75rem', marginTop: '0.5rem',
          }}>
            {loading ? 'Creating account...' : 'Create Account'}
          </button>
        </form>

        {/* Divider */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: '1rem',
          margin: '1.5rem 0', color: 'var(--color-text-muted)', fontSize: '0.8125rem',
        }}>
          <div style={{ flex: 1, height: '1px', background: 'var(--color-border)' }} />
          or sign up with
          <div style={{ flex: 1, height: '1px', background: 'var(--color-border)' }} />
        </div>

        {/* OAuth Buttons */}
        <div style={{ display: 'flex', gap: '0.75rem' }}>
          <button className="btn btn-secondary" style={{ flex: 1, padding: '0.625rem', fontSize: '0.8125rem' }}>
            🔵 Google
          </button>
          <button className="btn btn-secondary" style={{ flex: 1, padding: '0.625rem', fontSize: '0.8125rem' }}>
            🟦 Microsoft
          </button>
        </div>

        <p style={{
          textAlign: 'center', marginTop: '1.5rem',
          fontSize: '0.875rem', color: 'var(--color-text-secondary)',
        }}>
          Already have an account?{' '}
          <Link href="/login" style={{ color: 'var(--color-accent-blue)', fontWeight: '600' }}>
            Sign In
          </Link>
        </p>
      </div>
    </div>
  );
}
