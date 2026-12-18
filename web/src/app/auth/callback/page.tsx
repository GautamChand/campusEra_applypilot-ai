'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { setTokens, usersAPI } from '@/lib/api';

export default function OAuthCallbackPage() {
  const router = useRouter();
  const [status, setStatus] = useState('Completing sign-in...');

  useEffect(() => {
    const finish = async () => {
      try {
        const rawHash = window.location.hash.startsWith('#')
          ? window.location.hash.slice(1)
          : window.location.hash;
        const params = new URLSearchParams(rawHash || window.location.search);
        const accessToken = params.get('access_token');
        const refreshToken = params.get('refresh_token');
        const returnTo = params.get('return_to') || '/agent';

        if (!accessToken || !refreshToken) {
          router.replace('/login?oauth_error=missing_tokens');
          return;
        }

        setTokens(accessToken, refreshToken);
        const { data: user } = await usersAPI.getMe();
        localStorage.setItem('ht_user', JSON.stringify(user));

        if (user?.role === 'admin' && returnTo === '/agent') {
          router.replace('/admin');
        } else {
          router.replace(returnTo.startsWith('/') ? returnTo : '/agent');
        }
      } catch (err) {
        console.error('OAuth callback failed:', err);
        setStatus('Sign-in failed. Redirecting to login...');
        setTimeout(() => router.replace('/login?oauth_error=session_failed'), 1200);
      }
    };
    finish();
  }, [router]);

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem' }}>
      <div className="glass-card" style={{ maxWidth: '380px', width: '100%', padding: '2rem', textAlign: 'center' }}>
        <div style={{
          width: '48px', height: '48px', borderRadius: '14px',
          background: 'var(--color-accent-primary)', color: '#fff',
          display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
          fontSize: '1.25rem', fontWeight: '800', marginBottom: '1rem',
        }}>C</div>
        <h1 style={{ fontSize: '1.25rem', fontWeight: '800', marginBottom: '0.5rem' }}>CampusEra · ApplyPilot</h1>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>{status}</p>
      </div>
    </div>
  );
}
