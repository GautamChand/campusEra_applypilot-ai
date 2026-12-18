'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';

export default function LandingPage() {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const quickActions = [
    { icon: '🤖', title: '3-Mode Form Agent', sub: 'Auto, Semi & Manual', bg: '#FFE1EA', fg: '#FF3569', href: '/agent' },
    { icon: '📝', title: 'Job Profile & Docs', sub: 'Marksheets & Govt ID', bg: '#FFEDD5', fg: '#F97316', href: '/agent?tab=profile' },
    { icon: '📄', title: 'Resume Builder', sub: 'Parse & optimize PDF', bg: '#FFF1D2', fg: '#D97706', href: '/resume' },
    { icon: '🔐', title: 'Portal Sessions', sub: '1-time cookie login', bg: '#E0F2FE', fg: '#0284C7', href: '/agent?tab=setup' },
  ];

  const features = [
    {
      icon: '🔑',
      title: 'Unified Sign In (Google, Microsoft & Admin)',
      desc: 'One sign-in with Email, Google Mail, or Microsoft Mail — scans your placement inbox and grants Admin access automatically for admins.',
      bg: '#FFE1EA',
      fg: '#E51F52',
      href: '/login',
    },
    {
      icon: '🗂️',
      title: 'Job Profile & Document Vault',
      desc: 'Store academic details, 10th/12th marksheets, degree transcripts, and encrypted Govt ID once so every application form fills effortlessly.',
      bg: '#FFEDD5',
      fg: '#C2410C',
      href: '/agent?tab=profile',
    },
    {
      icon: '📄',
      title: 'AI Resume Parser & ATS Builder',
      desc: 'Parse your PDF/DOCX, audit ATS readiness against any role, and generate a clean Primary PDF Resume used automatically by the agent.',
      bg: '#FFF1D2',
      fg: '#B45309',
      href: '/resume',
    },
    {
      icon: '🔐',
      title: 'Smart Portal Session Cookies',
      desc: 'Greenhouse, Lever & Google Forms apply with zero login. Save cookies once for Workday, LinkedIn, or placement portals without endless sign-ins.',
      bg: '#E0F2FE',
      fg: '#0369A1',
      href: '/agent?tab=setup',
    },
    {
      icon: '🧠',
      title: '3-Mode Form Agent + AI HTML/CSS Parser',
      desc: 'Focused purely on filling job forms (never spamming no-reply emails) across Greenhouse, Lever, Workday + AI HTML/CSS extraction for custom portals.',
      bg: '#DCFCE7',
      fg: '#15803D',
      href: '/agent',
    },
    {
      icon: '📋',
      title: 'Live Job Application Log',
      desc: 'Track every job role, company, date & time applied, portal URL, mode used, and submission status in one clean audit log.',
      bg: '#EDE9FE',
      fg: '#6D28D9',
      href: '/agent?tab=history',
    },
  ];

  return (
    <div style={{ minHeight: '100vh' }}>
      {/* Clean CampusEra Top Bar */}
      <nav className="ce-navbar">
        <div className="container" style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          height: '64px',
        }}>
          <Link href="/" style={{ display: 'flex', alignItems: 'center', gap: '0.625rem', color: 'var(--color-text-primary)' }}>
            <div style={{
              width: '36px', height: '36px', borderRadius: '10px',
              background: 'var(--color-accent-primary)', display: 'flex',
              alignItems: 'center', justifyContent: 'center',
              fontSize: '1.05rem', fontWeight: '800', color: '#FFFFFF',
            }}>
              C
            </div>
            <span style={{ fontFamily: 'var(--font-heading)', fontSize: '1.25rem', fontWeight: '800', letterSpacing: '-0.02em' }}>
              Campus<span style={{ color: 'var(--color-accent-primary)' }}>Era</span>
              <span style={{ fontSize: '0.75rem', fontWeight: '600', color: 'var(--color-text-muted)', marginLeft: '0.45rem' }}>
                · ApplyPilot
              </span>
            </span>
          </Link>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Link href="/agent" className="btn btn-ghost btn-sm hide-mobile">
              Job Agent
            </Link>
            <Link href="/resume" className="btn btn-ghost btn-sm hide-mobile">
              Resume Builder
            </Link>
            <Link href="/login" className="btn btn-secondary btn-sm">
              Sign In
            </Link>
            <Link href="/signup" className="btn btn-primary btn-sm">
              Sign Up
            </Link>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section style={{
        paddingTop: '112px',
        paddingBottom: '4rem',
        paddingLeft: '1.5rem',
        paddingRight: '1.5rem',
        textAlign: 'center',
        opacity: mounted ? 1 : 0,
        transform: mounted ? 'translateY(0)' : 'translateY(12px)',
        transition: 'all 0.5s ease',
      }}>
        <div className="container" style={{ maxWidth: '880px' }}>
          <div style={{
            display: 'inline-flex', alignItems: 'center', gap: '0.5rem',
            padding: '0.4rem 1rem', borderRadius: '9999px',
            background: '#FFE1EA',
            fontSize: '0.8125rem', fontWeight: '700', color: '#E51F52',
            marginBottom: '1.5rem',
          }}>
            <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#41B686' }} />
            Live for Students &amp; Job Seekers · 3-Mode AI Agent
          </div>

          <h1 style={{
            fontSize: 'clamp(2.4rem, 5.5vw, 4rem)',
            fontWeight: '800',
            lineHeight: '1.08',
            letterSpacing: '-0.03em',
            marginBottom: '1.25rem',
            color: 'var(--color-text-primary)',
          }}>
            Your <span style={{ color: 'var(--color-accent-primary)' }}>Campus &amp; Career</span>,
            <br />
            One Tap Away.
          </h1>

          <p style={{
            fontSize: '1.0625rem',
            lineHeight: '1.7',
            color: 'var(--color-text-secondary)',
            maxWidth: '600px',
            margin: '0 auto 2rem',
          }}>
            Scan job emails, match against your resume, and let the browser agent fill portals for you — or keep full control with clean Semi and Manual modes.
          </p>

          <div style={{ display: 'flex', gap: '0.85rem', flexWrap: 'wrap', justifyContent: 'center', marginBottom: '2.75rem' }}>
            <Link href="/signup" className="btn btn-primary btn-lg">
              Create Free Account
            </Link>
            <Link href="#modes" className="btn btn-secondary btn-lg">
              See How It Works
            </Link>
          </div>

          {/* App-style 4 Quick-Action Tile Row (Matches CampusEra Home Screenshot) */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: '0.875rem',
            maxWidth: '780px',
            margin: '0 auto 2.5rem',
          }}>
            {quickActions.map((item) => (
              <Link key={item.title} href={item.href} style={{ textDecoration: 'none', color: 'inherit' }}>
                <div className="glass-card" style={{
                  padding: '1.1rem 1rem',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: '0.5rem',
                  background: '#FFFFFF',
                }}>
                  <div style={{
                    width: '44px', height: '44px', borderRadius: '14px',
                    background: item.bg, color: item.fg,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: '1.35rem',
                  }}>
                    {item.icon}
                  </div>
                  <div style={{ fontWeight: '700', fontSize: '0.9375rem', color: 'var(--color-text-primary)' }}>
                    {item.title}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                    {item.sub}
                  </div>
                </div>
              </Link>
            ))}
          </div>

          {/* 3 Agent Modes Bento */}
          <div id="modes" style={{
            display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: '1rem', textAlign: 'left',
          }}>
            {[
              {
                badge: 'MODE 1',
                title: '⚡ Total Automation',
                desc: 'Scans your inbox, matches your resume, opens portals, fills forms, and submits automatically.',
                pillBg: '#DCFCE7',
                pillFg: '#15803D',
              },
              {
                badge: 'MODE 2',
                title: '⏱️ Semi Mode',
                desc: 'Gives you hours to review or apply yourself — if you get busy, the agent finishes when the timer expires.',
                pillBg: '#FEF3C7',
                pillFg: '#B45309',
              },
              {
                badge: 'MODE 3',
                title: '🎛️ Total Control',
                desc: 'Extracts links, deadlines, and ATS match scores without touching any portal unless you click Apply.',
                pillBg: '#E0F2FE',
                pillFg: '#0369A1',
              },
            ].map((m) => (
              <div key={m.badge} className="glass-card" style={{ padding: '1.35rem' }}>
                <span style={{
                  display: 'inline-block',
                  fontSize: '0.6875rem', fontWeight: '700', letterSpacing: '0.05em',
                  padding: '0.2rem 0.6rem', borderRadius: '9999px',
                  background: m.pillBg, color: m.pillFg, marginBottom: '0.65rem',
                }}>
                  {m.badge}
                </span>
                <div style={{ fontFamily: 'var(--font-heading)', fontSize: '1.05rem', fontWeight: '700', marginBottom: '0.4rem' }}>
                  {m.title}
                </div>
                <div style={{ fontSize: '0.84rem', color: 'var(--color-text-secondary)', lineHeight: '1.55' }}>
                  {m.desc}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features Grid */}
      <section id="features" style={{ padding: '3.5rem 1.5rem 5rem' }}>
        <div className="container" style={{ maxWidth: '1000px' }}>
          <h2 style={{ fontSize: '2rem', fontWeight: '800', textAlign: 'center', marginBottom: '0.5rem' }}>
            Focused 6-Step Job Automation
          </h2>
          <p style={{
            textAlign: 'center', color: 'var(--color-text-secondary)',
            maxWidth: '580px', margin: '0 auto 2.5rem', fontSize: '0.9375rem',
          }}>
            No social noise — everything built around mail scanning, resume building, one-time portal sessions, AI form filling, and your application log.
          </p>

          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(275px, 1fr))',
            gap: '1.15rem',
          }}>
            {features.map((f) => (
              <Link key={f.title} href={f.href} style={{ textDecoration: 'none', color: 'inherit' }}>
                <div className="glass-card" style={{ padding: '1.5rem', height: '100%' }}>
                  <div style={{
                    width: '44px', height: '44px', borderRadius: '12px',
                    background: f.bg, color: f.fg,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: '1.35rem', marginBottom: '1rem',
                  }}>
                    {f.icon}
                  </div>
                  <h3 style={{ fontSize: '1.0625rem', fontWeight: '700', marginBottom: '0.4rem' }}>
                    {f.title}
                  </h3>
                  <p style={{ fontSize: '0.85rem', color: 'var(--color-text-secondary)', lineHeight: '1.6', marginBottom: '0.75rem' }}>
                    {f.desc}
                  </p>
                  <span style={{ fontSize: '0.8rem', fontWeight: '700', color: f.fg }}>
                    Open →
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* CTA Banner */}
      <section style={{ padding: '1rem 1.5rem 4.5rem' }}>
        <div className="container" style={{ maxWidth: '640px' }}>
          <div className="glass-card" style={{ padding: '2.5rem 2rem', textAlign: 'center', background: '#FFFFFF' }}>
            <h2 style={{ fontSize: '1.65rem', fontWeight: '800', marginBottom: '0.65rem' }}>
              Ready to Automate Applications?
            </h2>
            <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.9375rem', marginBottom: '1.75rem' }}>
              Create your account, upload your resume, and start applying across portals cleanly.
            </p>
            <Link href="/signup" className="btn btn-primary btn-lg">
              Get Started Free
            </Link>
          </div>
        </div>
      </section>

      {/* CampusEra-matching Dark Crisp Footer */}
      <footer style={{
        background: '#141414',
        color: '#E5E7EB',
        padding: '2rem 1.5rem',
      }}>
        <div className="container" style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          flexWrap: 'wrap', gap: '1rem',
        }}>
          <p style={{ fontSize: '0.8125rem', color: '#A1A1A6' }}>
            © 2026 CampusEra · ApplyPilot AI
          </p>
          <div style={{ display: 'flex', gap: '1.5rem', fontSize: '0.8125rem' }}>
            <Link href="/agent" style={{ color: '#E5E7EB' }}>Job Agent</Link>
            <Link href="/resume" style={{ color: '#E5E7EB' }}>Resume Builder</Link>
            <Link href="/login" style={{ color: '#E5E7EB' }}>Sign In</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
