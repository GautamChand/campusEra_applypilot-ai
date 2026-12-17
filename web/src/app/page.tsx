'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';

export default function LandingPage() {
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    setIsVisible(true);
  }, []);

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', overflow: 'hidden' }}>
      {/* Ambient Background Orbs */}
      <div style={{
        position: 'fixed', inset: 0, pointerEvents: 'none', zIndex: 0,
      }}>
        <div style={{
          position: 'absolute', top: '-10%', right: '-5%', width: '500px', height: '500px',
          borderRadius: '50%', background: 'radial-gradient(circle, rgba(59,130,246,0.08) 0%, transparent 70%)',
          animation: 'float 8s ease-in-out infinite',
        }} />
        <div style={{
          position: 'absolute', bottom: '-10%', left: '-5%', width: '600px', height: '600px',
          borderRadius: '50%', background: 'radial-gradient(circle, rgba(139,92,246,0.06) 0%, transparent 70%)',
          animation: 'float 10s ease-in-out infinite 2s',
        }} />
        <div style={{
          position: 'absolute', top: '40%', left: '50%', width: '300px', height: '300px',
          borderRadius: '50%', background: 'radial-gradient(circle, rgba(236,72,153,0.05) 0%, transparent 70%)',
          animation: 'float 7s ease-in-out infinite 4s',
        }} />
      </div>

      {/* Navigation */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.8)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div className="container" style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          height: '64px',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <div style={{
              width: '36px', height: '36px', borderRadius: '10px',
              background: 'var(--gradient-primary)', display: 'flex',
              alignItems: 'center', justifyContent: 'center',
              fontSize: '1.125rem', fontWeight: '800', color: 'white',
            }}>
              H
            </div>
            <span style={{
              fontSize: '1.25rem', fontWeight: '800',
              background: 'var(--gradient-primary)', WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}>
              ApplyPilot AI
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            <Link href="/agent" className="btn btn-ghost" style={{ color: 'var(--color-text-secondary)' }}>
              Job Agent
            </Link>
            <Link href="/login" className="btn btn-ghost" style={{ color: 'var(--color-text-secondary)' }}>
              Log In
            </Link>
            <Link href="/signup" className="btn btn-primary">
              Get Started Free
            </Link>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section style={{
        position: 'relative', zIndex: 1,
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
        minHeight: '100vh', padding: '6rem 1.5rem 4rem',
        textAlign: 'center',
        opacity: isVisible ? 1 : 0, transform: isVisible ? 'translateY(0)' : 'translateY(20px)',
        transition: 'all 0.8s cubic-bezier(0.4, 0, 0.2, 1)',
      }}>
        <div style={{
          display: 'inline-flex', alignItems: 'center', gap: '0.5rem',
          padding: '0.375rem 1rem', borderRadius: '9999px',
          background: 'rgba(59, 130, 246, 0.1)', border: '1px solid rgba(59, 130, 246, 0.2)',
          fontSize: '0.8125rem', fontWeight: '600', color: 'var(--color-accent-blue)',
          marginBottom: '1.5rem',
        }}>
          <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--color-accent-emerald)' }} />
          Open to All Job Seekers · Browser-First AI Job Agent
        </div>

        <h1 style={{
          fontSize: 'clamp(2.5rem, 6vw, 4.5rem)', fontWeight: '900',
          lineHeight: '1.05', letterSpacing: '-0.04em',
          maxWidth: '820px', marginBottom: '1.5rem',
        }}>
          <span style={{ color: 'var(--color-text-primary)' }}>Apply to Jobs.</span>
          <br />
          <span style={{
            background: 'var(--gradient-primary)', WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
          }}>
            Your Way, On Autopilot.
          </span>
        </h1>

        <p style={{
          fontSize: '1.125rem', lineHeight: '1.7',
          color: 'var(--color-text-secondary)',
          maxWidth: '640px', marginBottom: '2.5rem',
        }}>
          Connect your email, match openings against your resume, and let our browser agent fill portals automatically — or stay in semi or full manual control.
        </p>

        <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', justifyContent: 'center' }}>
          <Link href="/signup" className="btn btn-primary btn-lg" style={{
            padding: '0.875rem 2.5rem', fontSize: '1rem',
            boxShadow: '0 0 30px rgba(59, 130, 246, 0.2)',
          }}>
            Start Applying Free
          </Link>
          <Link href="#modes" className="btn btn-secondary btn-lg" style={{
            padding: '0.875rem 2.5rem', fontSize: '1rem',
          }}>
            Explore 3 Modes
          </Link>
        </div>

        {/* 3 Modes Strip */}
        <div id="modes" style={{
          display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
          gap: '1rem', maxWidth: '860px', width: '100%', marginTop: '3.5rem', textAlign: 'left',
        }}>
          {[
            {
              badge: 'MODE 1',
              title: '⚡ Total Automation',
              desc: 'Agent scans your inbox, matches your resume, opens the portal, fills forms, and submits automatically.',
              color: '#22c55e',
            },
            {
              badge: 'MODE 2',
              title: '⏱️ Semi Mode',
              desc: 'Waits for you to fill or review for your chosen hours — if you get busy, the agent auto-fills when time expires.',
              color: '#f59e0b',
            },
            {
              badge: 'MODE 3',
              title: '🎛️ Total Control',
              desc: 'Agent only extracts links, deadlines, and ATS scores. It never touches or submits a form without your click.',
              color: '#3b82f6',
            },
          ].map((m) => (
            <div key={m.badge} className="glass-card" style={{ padding: '1.25rem', borderColor: `${m.color}35` }}>
              <div style={{ fontSize: '0.6875rem', fontWeight: '700', color: m.color, letterSpacing: '0.06em', marginBottom: '0.35rem' }}>
                {m.badge}
              </div>
              <div style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '0.35rem' }}>{m.title}</div>
              <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', lineHeight: '1.5' }}>{m.desc}</div>
            </div>
          ))}
        </div>
      </section>

      {/* Features Grid */}
      <section id="features" style={{
        position: 'relative', zIndex: 1,
        padding: '5rem 1.5rem',
      }}>
        <div className="container">
          <h2 style={{
            fontSize: '2rem', fontWeight: '800', textAlign: 'center',
            marginBottom: '0.75rem',
          }}>
            Everything You Need
          </h2>
          <p style={{
            textAlign: 'center', color: 'var(--color-text-secondary)',
            marginBottom: '3rem', maxWidth: '560px', margin: '0 auto 3rem',
          }}>
            Built for any job seeker — automate applications, track ATS matches, and manage portals in one place
          </p>

          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
            gap: '1.5rem',
            maxWidth: '1000px', margin: '0 auto',
          }}>
            {[
              {
                icon: '🤖', title: 'AI Job Agent (3 Modes)',
                desc: 'Scans your inbox for job offers, scores against your resume, and applies via browser in Total Auto, Semi, or Manual mode.',
                color: 'var(--color-accent-purple)',
                href: '/agent',
              },
              {
                icon: '🌐', title: 'Browser Portal Filler',
                desc: 'Isolated Playwright browser sessions for Workday, Greenhouse, Eightfold, Unstop, and generic application forms.',
                color: 'var(--color-accent-emerald)',
                href: '/agent',
              },
              {
                icon: '📄', title: 'Resume & ATS Analyzer',
                desc: 'Upload your PDF/DOCX resume, extract skills automatically, and check ATS match scores before applying.',
                color: 'var(--color-accent-amber)',
                href: '/resume',
              },
              {
                icon: '💼', title: 'Job Board & Tracker',
                desc: 'Browse open opportunities, track deadlines, and monitor every submitted application in real time.',
                color: 'var(--color-accent-blue)',
                href: '/jobs',
              },
              {
                icon: '💬', title: 'Community Feed',
                desc: 'Share referrals, interview experiences, and career updates with peers and alumni.',
                color: 'var(--color-accent-pink)',
                href: '/feed',
              },
              {
                icon: '📱', title: 'Real-Time Chat',
                desc: 'Direct and group messaging with file sharing, reactions, read receipts, and typing indicators.',
                color: 'var(--color-accent-blue)',
                href: '/messages',
              },
            ].map((feature, i) => (
              <Link key={feature.title} href={feature.href} style={{ textDecoration: 'none', color: 'inherit' }}>
                <div className="glass-card" style={{
                  padding: '1.75rem',
                  animation: `slideUp 0.5s ease-out ${0.1 * i}s both`,
                  cursor: 'pointer', transition: 'all 0.25s ease',
                }}
                  onMouseEnter={e => { e.currentTarget.style.borderColor = `${feature.color}`; e.currentTarget.style.transform = 'translateY(-4px)'; }}
                  onMouseLeave={e => { e.currentTarget.style.borderColor = 'var(--glass-border)'; e.currentTarget.style.transform = 'translateY(0)'; }}
                >
                  <div style={{
                    width: '48px', height: '48px', borderRadius: 'var(--radius-md)',
                    background: `${feature.color}15`,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: '1.5rem', marginBottom: '1rem',
                  }}>
                    {feature.icon}
                  </div>
                  <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>
                    {feature.title}
                  </h3>
                  <p style={{
                    fontSize: '0.875rem', color: 'var(--color-text-secondary)',
                    lineHeight: '1.6', marginBottom: '0.75rem',
                  }}>
                    {feature.desc}
                  </p>
                  <span style={{ fontSize: '0.75rem', color: feature.color, fontWeight: '600' }}>
                    {feature.href === '#' ? 'Coming Soon →' : 'Open →'}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section style={{
        position: 'relative', zIndex: 1,
        padding: '5rem 1.5rem',
      }}>
        <div className="container" style={{ textAlign: 'center' }}>
          <div className="glass-card" style={{
            padding: '3rem 2rem', maxWidth: '600px', margin: '0 auto',
            background: 'linear-gradient(135deg, rgba(59,130,246,0.08), rgba(139,92,246,0.08))',
            borderColor: 'rgba(59,130,246,0.15)',
          }}>
            <h2 style={{ fontSize: '1.75rem', fontWeight: '800', marginBottom: '1rem' }}>
              Ready to Get Started?
            </h2>
            <p style={{
              color: 'var(--color-text-secondary)', marginBottom: '2rem',
              maxWidth: '460px', margin: '0 auto 2rem',
            }}>
              Create your free account, upload your resume, and choose how much control you want over job applications.
            </p>
            <Link href="/signup" className="btn btn-primary btn-lg" style={{
              padding: '1rem 3rem', fontSize: '1rem',
            }}>
              Create Your Account
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer style={{
        position: 'relative', zIndex: 1,
        borderTop: '1px solid var(--glass-border)',
        padding: '2rem 1.5rem',
      }}>
        <div className="container" style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          flexWrap: 'wrap', gap: '1rem',
        }}>
          <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>
            © 2026 ApplyPilot AI (Hill Talks) — Automated Job Application Platform
          </p>
          <div style={{ display: 'flex', gap: '1.5rem' }}>
            <a href="#" style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Privacy</a>
            <a href="#" style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Terms</a>
            <a href="#" style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Contact</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
