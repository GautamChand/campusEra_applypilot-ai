'use client';

import { useState, useEffect, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { authAPI, setTokens } from '@/lib/api';
import { useDarkMode } from '@/components/CampusThemeSync';
import { SunIcon, MoonIcon } from '@/components/AgentIcons';

export default function SignupPage() {
  const router = useRouter();
  const { dark, toggle: toggleDark } = useDarkMode();
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    display_name: '',
    password: '',
    confirmPassword: '',
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [oauthStatus, setOauthStatus] = useState<{ google_configured: boolean; microsoft_configured: boolean }>({
    google_configured: false,
    microsoft_configured: false,
  });

  useEffect(() => {
    authAPI.oauthStatus().then(({ data }) => setOauthStatus(data)).catch(() => {});
  }, []);

  const handleOAuth = (provider: 'google' | 'microsoft') => {
    setError('');
    window.location.href = authAPI.oauthStartUrl(provider, '/agent');
  };

  const handleChange = (field: string, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const pwChecks = {
    len: formData.password.length >= 8,
    upper: /[A-Z]/.test(formData.password),
    lower: /[a-z]/.test(formData.password),
    digit: /\d/.test(formData.password),
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');

    if (formData.password !== formData.confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    if (!pwChecks.len || !pwChecks.upper || !pwChecks.lower || !pwChecks.digit) {
      setError('Password must be 8+ characters with at least 1 uppercase letter, 1 lowercase letter, and 1 digit.');
      return;
    }

    setLoading(true);

    try {
      const { data } = await authAPI.signup({
        email: formData.email.trim(),
        username: formData.username.trim().toLowerCase(),
        password: formData.password,
        display_name: formData.display_name.trim() || undefined,
      });
      setTokens(data.access_token, data.refresh_token);
      localStorage.setItem('ht_user', JSON.stringify(data.user));
      router.push(data.user?.role === 'admin' ? '/admin' : '/agent');
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError(detail.map((e: any) => e.msg || JSON.stringify(e)).join('. '));
      } else {
        setError('Signup failed. Please check your details and try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      padding: '1.5rem', position: 'relative',
    }}>
      <button
        type="button"
        onClick={toggleDark}
        aria-label="Toggle dark mode"
        className="btn btn-secondary btn-icon"
        style={{ position: 'fixed', top: '1rem', right: '1rem', zIndex: 20 }}
      >
        {dark ? <SunIcon size={16} /> : <MoonIcon size={16} />}
      </button>
      <div className="glass-card animate-fade-in" style={{
        width: '100%', maxWidth: '420px', padding: '2.5rem',
        position: 'relative', zIndex: 1,
      }}>
        {/* Logo */}
        <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
          <div style={{
            width: '48px', height: '48px', borderRadius: '14px',
            background: 'var(--color-accent-primary)', display: 'inline-flex',
            alignItems: 'center', justifyContent: 'center',
            fontSize: '1.375rem', fontWeight: '800', color: 'white',
            marginBottom: '1rem', transition: 'background-color 1.8s ease',
          }}>
            C
          </div>
          <h1 style={{ fontSize: '1.5rem', fontWeight: '800', marginBottom: '0.375rem' }}>
            Join Campus<span className="ce-highlight">Era</span>
          </h1>
          <h1 style={{ fontSize: '1.5rem', fontWeight: '800', marginBottom: '0.375rem' }}>
            Join CampusEra
          </h1>
          <p style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)' }}>
            Create your free ApplyPilot AI account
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
            <label className="input-label" htmlFor="signup-email">Email (Gmail, Outlook, or College)</label>
            <input
              id="signup-email"
              className="input"
              type="email"
              placeholder="you@gmail.com"
              value={formData.email}
              onChange={(e) => handleChange('email', e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div>
            <label className="input-label" htmlFor="signup-password">Password</label>
            <input
              id="signup-password"
              className="input"
              type="password"
              placeholder="Min. 8 chars, A-Z, a-z, 0-9"
              value={formData.password}
              onChange={(e) => handleChange('password', e.target.value)}
              required
              minLength={8}
              autoComplete="new-password"
            />
            <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', marginTop: '0.35rem', fontSize: '0.68rem' }}>
              {[
                { ok: pwChecks.len, label: '8+ chars' },
                { ok: pwChecks.upper, label: 'Uppercase' },
                { ok: pwChecks.lower, label: 'Lowercase' },
                { ok: pwChecks.digit, label: 'Number' },
              ].map(rule => (
                <span key={rule.label} style={{
                  padding: '2px 7px', borderRadius: '99px',
                  background: rule.ok ? '#DCFCE7' : '#F3F4F6',
                  color: rule.ok ? '#15803D' : '#6B7280',
                  fontWeight: '600',
                }}>
                  {rule.ok ? '✓' : '·'} {rule.label}
                </span>
              ))}
            </div>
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
              autoComplete="new-password"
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
          <button
            type="button"
            onClick={() => handleOAuth('google')}
            className="btn btn-secondary"
            style={{ flex: 1, padding: '0.625rem', fontSize: '0.8125rem' }}
          >
            🔵 Google Mail
          </button>
          <button
            type="button"
            onClick={() => handleOAuth('microsoft')}
            className="btn btn-secondary"
            style={{ flex: 1, padding: '0.625rem', fontSize: '0.8125rem' }}
          >
            🟦 Microsoft Mail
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
