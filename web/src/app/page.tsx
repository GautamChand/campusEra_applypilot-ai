'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { useDarkMode } from '@/components/CampusThemeSync';
import InfoTip from '@/components/InfoTip';
import { AutoBoltIcon, SemiSlidersIcon, ControlShieldIcon, TargetFormIcon, SunIcon, MoonIcon } from '@/components/AgentIcons';

export default function LandingPage() {
  const [mounted, setMounted] = useState(false);
  const { dark, toggle: toggleDark } = useDarkMode();

  useEffect(() => {
    setMounted(true);
  }, []);

  const quickActions = [
    { icon: <AutoBoltIcon size={21} />, title: '3-Mode Agent', sub: 'Auto · Semi · Manual', bg: '#FFE1EA', fg: '#FF3569', href: '/agent' },
    { icon: <TargetFormIcon size={21} />, title: 'Form Extractor', sub: 'HTML/CSS + Profile', bg: '#FFEDD5', fg: '#F97316', href: '/agent?tab=modes' },
    { icon: <SemiSlidersIcon size={21} />, title: 'Resume ATS', sub: 'Parse & optimize PDF', bg: '#FFF1D2', fg: '#D97706', href: '/resume' },
    { icon: <ControlShieldIcon size={21} />, title: 'Portal Sessions', sub: 'In-page 1-time auth', bg: '#E0F2FE', fg: '#0284C7', href: '/agent?tab=setup' },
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
              Campus<span className="ce-highlight">Era</span>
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
              Resume
            </Link>
            <button type="button" onClick={toggleDark} aria-label="Toggle dark mode" className="btn btn-secondary btn-icon">
              {dark ? <SunIcon size={16} /> : <MoonIcon size={16} />}
            </button>
            <Link href="/login" className="btn btn-secondary btn-sm">
              Sign In
            </Link>
            <Link href="/signup" className="btn btn-primary ce-btn-3d btn-sm">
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
          <div className="ce-live-pill" style={{ marginBottom: '1.5rem' }}>
            <span className="ce-live-dot" />
            Live now for GEHU &amp; GEU · ApplyPilot AI
          </div>

          <h1 style={{
            fontSize: 'clamp(2.4rem, 5.5vw, 4rem)',
            fontWeight: '800',
            lineHeight: '1.08',
            letterSpacing: '-0.03em',
            marginBottom: '1.15rem',
            color: 'var(--color-text-primary)',
          }}>
            Your <span className="ce-highlight">Campus &amp; Career</span>,
            <br />
            One Tap Away.
          </h1>

          <p style={{
            fontSize: '1rem',
            lineHeight: '1.65',
            color: 'var(--color-text-secondary)',
            maxWidth: '520px',
            margin: '0 auto 1.85rem',
          }}>
            Scan job emails, match your resume, and fill application forms automatically — zero clutter.
          </p>

          <div style={{ display: 'flex', gap: '0.85rem', flexWrap: 'wrap', justifyContent: 'center', marginBottom: '2.75rem' }}>
            <div className="ce-cta-glitter-wrap">
              <span className="ce-pulse-ring" />
              <Link href="/signup" className="btn btn-primary ce-btn-3d btn-lg">
                Create Free Account
              </Link>
            </div>
            <Link href="#modes" className="btn btn-secondary btn-lg">
              See Modes
            </Link>
          </div>

          {/* App-style 4 Quick-Action Tile Row */}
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
                  background: 'var(--color-bg-card)',
                }}>
                  <div style={{
                    width: '44px', height: '44px', borderRadius: '14px',
                    background: item.bg, color: item.fg,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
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

          {/* 3 Agent Modes Bento (Clean SVG Icons + InfoTip) */}
          <div id="modes" style={{
            display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: '1rem', textAlign: 'left',
          }}>
            {[
              {
                badge: 'MODE 1',
                title: 'Total Automation',
                icon: <AutoBoltIcon size={18} />,
                desc: 'Scans your inbox, matches your resume, opens portals, fills forms, and submits automatically.',
                pillBg: '#DCFCE7',
                pillFg: '#15803D',
              },
              {
                badge: 'MODE 2',
                title: 'Semi Mode',
                icon: <SemiSlidersIcon size={18} />,
                desc: 'Waits a preset window for manual review — auto-fills cleanly if you get busy.',
                pillBg: '#FEF3C7',
                pillFg: '#B45309',
              },
              {
                badge: 'MODE 3',
                title: 'Total Control',
                icon: <ControlShieldIcon size={18} />,
                desc: 'Prepares Dry Run previews only — never submits unless you click Apply.',
                pillBg: '#E0F2FE',
                pillFg: '#0369A1',
              },
            ].map((m) => (
              <div key={m.badge} className="glass-card" style={{ padding: '1.25rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.65rem' }}>
                  <span style={{
                    display: 'inline-flex', alignItems: 'center', gap: '0.35rem',
                    fontSize: '0.6875rem', fontWeight: '700', letterSpacing: '0.05em',
                    padding: '0.2rem 0.65rem', borderRadius: '9999px',
                    background: m.pillBg, color: m.pillFg,
                  }}>
                    {m.icon} {m.badge}
                  </span>
                  <InfoTip text={m.desc} />
                </div>
                <div style={{ fontFamily: 'var(--font-heading)', fontSize: '1.05rem', fontWeight: '700' }}>
                  {m.title}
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

      {/* 3D Glitter CTA Banner (matches campusera.in bottom showcase) */}
      <section style={{ padding: '1rem 1.5rem 4.5rem' }}>
        <div className="container" style={{ maxWidth: '720px' }}>
          <div className="ce-cta-stage">
            {[
              { left: '12%', bottom: '18%', size: 6, dur: '4.6s', delay: '0s', bg: '#FF2A85' },
              { left: '24%', bottom: '10%', size: 5, dur: '5.4s', delay: '1.2s', bg: '#FFCC00' },
              { left: '44%', bottom: '14%', size: 7, dur: '4.2s', delay: '0.6s', bg: '#32ADE6' },
              { left: '68%', bottom: '12%', size: 6, dur: '5.1s', delay: '1.8s', bg: '#41B686' },
              { left: '84%', bottom: '20%', size: 5, dur: '4.8s', delay: '0.9s', bg: '#FF9500' },
              { left: '91%', bottom: '8%', size: 7, dur: '5.8s', delay: '2.2s', bg: '#FF2A85' },
            ].map((p, i) => (
              <span
                key={i}
                className="ce-glitter-dot"
                style={{
                  left: p.left,
                  bottom: p.bottom,
                  width: `${p.size}px`,
                  height: `${p.size}px`,
                  background: p.bg,
                  boxShadow: `0 0 10px ${p.bg}`,
                  animationDuration: p.dur,
                  animationDelay: p.delay,
                }}
              />
            ))}
            <div style={{ position: 'relative', zIndex: 2 }}>
              <h2 style={{ fontSize: 'clamp(1.5rem, 3.2vw, 2.25rem)', fontWeight: '800', color: '#FFFFFF', marginBottom: '0.65rem' }}>
                Ready to simplify your <span className="ce-highlight">applications?</span>
              </h2>
              <p style={{ color: 'rgba(255,255,255,0.68)', fontSize: '0.95rem', marginBottom: '1.9rem' }}>
                Create your profile once and let ApplyPilot handle every portal cleanly.
              </p>
              <div className="ce-cta-glitter-wrap">
                <span className="ce-pulse-ring" />
                <span className="ce-pulse-ring ce-pulse-ring--delay" />
                <Link href="/signup" className="btn btn-primary ce-btn-3d btn-lg">
                  Get Started Free →
                </Link>
              </div>
            </div>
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
