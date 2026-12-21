'use client';

import { useState, useEffect, FormEvent } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { authAPI, setTokens } from '@/lib/api';
import { useDarkMode } from '@/components/CampusThemeSync';
import { SunIcon, MoonIcon } from '@/components/AgentIcons';

export default function LoginPage() {
  const router = useRouter();
  const { dark, toggle: toggleDark } = useDarkMode();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [oauthStatus, setOauthStatus] = useState<{ google_configured: boolean; microsoft_configured: boolean }>({
    google_configured: false,
    microsoft_configured: false,
  });

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const resetTok = params.get('reset_token');
    if (resetTok) {
      router.replace(`/forgot-password?reset_token=${encodeURIComponent(resetTok)}`);
      return;
    }
    const oauthErr = params.get('oauth_error');
    if (oauthErr) {
      const errMap: Record<string, string> = {
        google_not_configured: 'Google Mail OAuth Client ID/Secret is not configured on the backend yet. Sign in with Email & Password below, or add GOOGLE_CLIENT_ID & GOOGLE_CLIENT_SECRET in backend .env.',
        microsoft_not_configured: 'Microsoft Mail OAuth Client ID/Secret is not configured on the backend yet. Sign in with Email & Password below, or add MICROSOFT_CLIENT_ID & MICROSOFT_CLIENT_SECRET in backend .env.',
        access_denied: 'OAuth sign-in was cancelled.',
      };
      setError(errMap[oauthErr] || `OAuth error: ${oauthErr}`);
    }
    authAPI.oauthStatus().then(({ data }) => setOauthStatus(data)).catch(() => {});
  }, [router]);

  const handleOAuth = (provider: 'google' | 'microsoft') => {
    setError('');
    window.location.href = authAPI.oauthStartUrl(provider, '/agent');
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const { data } = await authAPI.login({ email: email.trim(), password });
      setTokens(data.access_token, data.refresh_token);
      localStorage.setItem('ht_user', JSON.stringify(data.user));
      if (data.user?.role === 'admin') {
        router.push('/admin');
      } else {
        router.push('/agent');
      }
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Invalid email or password. Please check your credentials or Sign Up.');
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
            Welcome <span className="ce-highlight">Back</span>
          </h1>
          <p style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)' }}>
            Campus<span className="ce-highlight">Era</span> · ApplyPilot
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

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <div>
            <label className="input-label" htmlFor="login-email">Email</label>
            <input
              id="login-email"
              className="input"
              type="email"
              placeholder="you@gmail.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div>
            <label className="input-label" htmlFor="login-password">Password</label>
            <input
              id="login-password"
              className="input"
              type="password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
            <Link href="/forgot-password" style={{
              fontSize: '0.8125rem', color: 'var(--color-accent-blue)',
            }}>
              Forgot password?
            </Link>
          </div>

          <button type="submit" className="btn btn-primary btn-lg w-full" disabled={loading} style={{
            width: '100%', padding: '0.75rem',
          }}>
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        {/* Divider */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: '1rem',
          margin: '1.5rem 0', color: 'var(--color-text-muted)', fontSize: '0.8125rem',
        }}>
          <div style={{ flex: 1, height: '1px', background: 'var(--color-border)' }} />
          or continue with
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
          textAlign: 'center', marginTop: '0.75rem',
          fontSize: '0.72rem', color: 'var(--color-text-muted)',
        }}>
          Authorized admin emails are granted Admin access automatically on sign-in.
        </p>

        <p style={{
          textAlign: 'center', marginTop: '1.5rem',
          fontSize: '0.875rem', color: 'var(--color-text-secondary)',
        }}>
          Don&apos;t have an account?{' '}
          <Link href="/signup" style={{ color: 'var(--color-accent-blue)', fontWeight: '600' }}>
            Sign Up
          </Link>
        </p>
      </div>
    </div>
  );
}
