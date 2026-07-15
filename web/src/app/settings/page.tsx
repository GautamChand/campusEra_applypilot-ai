'use client';

import { useState, useEffect, FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { usersAPI, clearTokens } from '@/lib/api';

interface UserProfile {
  id: string;
  email: string;
  username: string;
  role: string;
  is_verified: boolean;
  is_email_verified: boolean;
  profile?: {
    display_name?: string;
    bio?: string;
    avatar_url?: string;
    campus?: string;
    department?: string;
    year?: string;
    phone?: string;
    website?: string;
    location?: string;
  };
}

const CAMPUSES = ['Deemed', 'Dehradun', 'Bhimtal', 'Haldwani'];
const YEARS = ['1st Year', '2nd Year', '3rd Year', '4th Year', '5th Year', 'Alumni', 'Faculty', 'Staff'];

export default function SettingsPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');
  const [activeSection, setActiveSection] = useState<'profile' | 'account' | 'privacy'>('profile');

  // Profile form
  const [displayName, setDisplayName] = useState('');
  const [bio, setBio] = useState('');
  const [campus, setCampus] = useState('');
  const [department, setDepartment] = useState('');
  const [year, setYear] = useState('');
  const [phone, setPhone] = useState('');
  const [website, setWebsite] = useState('');
  const [location, setLocation] = useState('');

  useEffect(() => {
    loadProfile();
  }, []);

  const loadProfile = async () => {
    try {
      const { data } = await usersAPI.getMe();
      setUser(data);
      setDisplayName(data.profile?.display_name || '');
      setBio(data.profile?.bio || '');
      setCampus(data.profile?.campus || '');
      setDepartment(data.profile?.department || '');
      setYear(data.profile?.year || '');
      setPhone(data.profile?.phone || '');
      setWebsite(data.profile?.website || '');
      setLocation(data.profile?.location || '');
    } catch (err) {
      console.error('Failed to load profile:', err);
      router.push('/login');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');

    try {
      await usersAPI.updateProfile({
        display_name: displayName,
        bio,
        campus: campus || undefined,
        department: department || undefined,
        year: year || undefined,
        phone: phone || undefined,
        website: website || undefined,
        location: location || undefined,
      });
      setSuccess('Profile updated successfully!');
      // Update local storage
      const stored = JSON.parse(localStorage.getItem('ht_user') || '{}');
      stored.profile = { ...stored.profile, display_name: displayName, bio, campus, department, year };
      localStorage.setItem('ht_user', JSON.stringify(stored));
      setTimeout(() => setSuccess(''), 3000);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update profile');
    } finally {
      setSaving(false);
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 5 * 1024 * 1024) {
      setError('Image must be under 5MB');
      return;
    }

    try {
      const { data } = await usersAPI.uploadAvatar(file);
      setUser(prev => prev ? { ...prev, profile: { ...prev.profile, avatar_url: data.avatar_url } } : prev);
      setSuccess('Avatar updated!');
      setTimeout(() => setSuccess(''), 3000);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to upload avatar');
    }
  };

  const handleLogout = () => {
    clearTokens();
    router.push('/login');
  };

  const getInitials = (name?: string) => {
    if (!name) return '?';
    return name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
  };

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div className="animate-pulse" style={{ color: 'var(--color-text-secondary)' }}>Loading settings...</div>
      </div>
    );
  }

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Top Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', height: '56px', maxWidth: '700px', margin: '0 auto', padding: '0 1.5rem' }}>
          <button onClick={() => router.back()} className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</button>
          <h1 style={{ fontSize: '1.125rem', fontWeight: '700' }}>Settings</h1>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '700px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Section Tabs */}
        <div style={{ display: 'flex', gap: '0.25rem', marginBottom: '1.5rem', background: 'var(--color-bg-secondary)', borderRadius: 'var(--radius-md)', padding: '4px' }}>
          {(['profile', 'account', 'privacy'] as const).map(section => (
            <button
              key={section}
              onClick={() => setActiveSection(section)}
              className="btn"
              style={{
                flex: 1, borderRadius: 'var(--radius-sm)', padding: '0.5rem',
                background: activeSection === section ? 'var(--color-bg-tertiary)' : 'transparent',
                color: activeSection === section ? 'var(--color-text-primary)' : 'var(--color-text-muted)',
                fontWeight: activeSection === section ? '600' : '400',
                textTransform: 'capitalize', fontSize: '0.875rem',
                border: 'none',
              }}
            >
              {section}
            </button>
          ))}
        </div>

        {/* Alerts */}
        {success && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: 'rgba(16, 185, 129, 0.1)', border: '1px solid rgba(16, 185, 129, 0.2)',
            color: 'var(--color-accent-emerald)', fontSize: '0.8125rem', marginBottom: '1.25rem',
          }}>
            ✓ {success}
          </div>
        )}
        {error && (
          <div style={{
            padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)',
            background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.2)',
            color: 'var(--color-accent-red)', fontSize: '0.8125rem', marginBottom: '1.25rem',
          }}>
            {error}
          </div>
        )}

        {/* Profile Section */}
        {activeSection === 'profile' && (
          <div className="animate-fade-in">
            {/* Avatar */}
            <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>Profile Picture</h3>
              <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem' }}>
                <div style={{
                  width: '80px', height: '80px', borderRadius: '50%', flexShrink: 0,
                  background: user?.profile?.avatar_url ? `url(${user.profile.avatar_url}) center/cover` : 'var(--gradient-primary)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: '1.75rem', fontWeight: '800', color: 'white',
                  border: '3px solid var(--color-border)',
                }}>
                  {!user?.profile?.avatar_url && getInitials(displayName || user?.username)}
                </div>
                <div>
                  <label className="btn btn-secondary btn-sm" style={{ cursor: 'pointer' }}>
                    Upload Photo
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleAvatarUpload} style={{ display: 'none' }} />
                  </label>
                  <p style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '0.5rem' }}>
                    JPG, PNG, or WebP. Max 5MB.
                  </p>
                </div>
              </div>
            </div>

            {/* Profile Form */}
            <form onSubmit={handleSaveProfile}>
              <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
                <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1.25rem' }}>Personal Information</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  <div>
                    <label className="input-label">Display Name</label>
                    <input className="input" value={displayName} onChange={e => setDisplayName(e.target.value)} placeholder="Your name" maxLength={100} />
                  </div>
                  <div>
                    <label className="input-label">Bio</label>
                    <textarea className="textarea" value={bio} onChange={e => setBio(e.target.value)} placeholder="Tell people about yourself..." maxLength={500} rows={3} />
                    <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textAlign: 'right', marginTop: '4px' }}>{bio.length}/500</div>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                    <div>
                      <label className="input-label">Campus</label>
                      <select className="input" value={campus} onChange={e => setCampus(e.target.value)} style={{ cursor: 'pointer' }}>
                        <option value="">Select campus</option>
                        {CAMPUSES.map(c => <option key={c} value={c}>{c}</option>)}
                      </select>
                    </div>
                    <div>
                      <label className="input-label">Year</label>
                      <select className="input" value={year} onChange={e => setYear(e.target.value)} style={{ cursor: 'pointer' }}>
                        <option value="">Select year</option>
                        {YEARS.map(y => <option key={y} value={y}>{y}</option>)}
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="input-label">Department</label>
                    <input className="input" value={department} onChange={e => setDepartment(e.target.value)} placeholder="e.g. Computer Science" />
                  </div>
                </div>
              </div>

              <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
                <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1.25rem' }}>Contact & Links</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  <div>
                    <label className="input-label">Phone</label>
                    <input className="input" value={phone} onChange={e => setPhone(e.target.value)} placeholder="+91 98765 43210" />
                  </div>
                  <div>
                    <label className="input-label">Website</label>
                    <input className="input" value={website} onChange={e => setWebsite(e.target.value)} placeholder="https://yoursite.com" />
                  </div>
                  <div>
                    <label className="input-label">Location</label>
                    <input className="input" value={location} onChange={e => setLocation(e.target.value)} placeholder="Dehradun, Uttarakhand" />
                  </div>
                </div>
              </div>

              <button type="submit" className="btn btn-primary btn-lg w-full" disabled={saving} style={{ width: '100%' }}>
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
            </form>
          </div>
        )}

        {/* Account Section */}
        {activeSection === 'account' && (
          <div className="animate-fade-in">
            <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>Account Details</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem 0', borderBottom: '1px solid var(--color-border)' }}>
                  <div>
                    <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Email</div>
                    <div style={{ fontSize: '0.9375rem', fontWeight: '500' }}>{user?.email}</div>
                  </div>
                  <span className={`badge ${user?.is_email_verified ? 'badge-green' : 'badge-amber'}`}>
                    {user?.is_email_verified ? 'Verified' : 'Unverified'}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem 0', borderBottom: '1px solid var(--color-border)' }}>
                  <div>
                    <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Username</div>
                    <div style={{ fontSize: '0.9375rem', fontWeight: '500' }}>@{user?.username}</div>
                  </div>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem 0' }}>
                  <div>
                    <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Role</div>
                    <div style={{ fontSize: '0.9375rem', fontWeight: '500', textTransform: 'capitalize' }}>{user?.role}</div>
                  </div>
                  <span className={`badge ${user?.role === 'admin' ? 'badge-red' : 'badge-blue'}`}>{user?.role}</span>
                </div>
              </div>
            </div>

            <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>Security</h3>
              <button className="btn btn-secondary w-full" style={{ width: '100%', marginBottom: '0.75rem' }}>
                Change Password
              </button>
              <button className="btn btn-secondary w-full" style={{ width: '100%' }}>
                Two-Factor Authentication
              </button>
            </div>

            <div className="glass-card" style={{ padding: '1.5rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem', color: 'var(--color-accent-red)' }}>Danger Zone</h3>
              <button onClick={handleLogout} className="btn btn-danger w-full" style={{ width: '100%', marginBottom: '0.75rem' }}>
                Log Out
              </button>
              <button className="btn btn-secondary w-full" style={{ width: '100%', color: 'var(--color-accent-red)', borderColor: 'rgba(239,68,68,0.3)' }}>
                Delete Account
              </button>
            </div>
          </div>
        )}

        {/* Privacy Section */}
        {activeSection === 'privacy' && (
          <div className="animate-fade-in">
            <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.25rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1.25rem' }}>Privacy Settings</h3>
              {[
                { label: 'Private Account', desc: 'Only approved followers can see your posts', key: 'private' },
                { label: 'Show Online Status', desc: 'Let others know when you\'re active', key: 'online' },
                { label: 'Allow Messages from Anyone', desc: 'Receive messages from non-followers', key: 'messages' },
                { label: 'Show in Search Results', desc: 'Let people find you via search', key: 'search' },
              ].map((setting, i) => (
                <div key={setting.key} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: '0.875rem 0',
                  borderBottom: i < 3 ? '1px solid var(--color-border)' : 'none',
                }}>
                  <div>
                    <div style={{ fontSize: '0.9375rem', fontWeight: '500' }}>{setting.label}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>{setting.desc}</div>
                  </div>
                  {/* Toggle Switch */}
                  <label style={{ position: 'relative', display: 'inline-block', width: '44px', height: '24px', cursor: 'pointer' }}>
                    <input type="checkbox" defaultChecked={setting.key !== 'private'} style={{ opacity: 0, width: 0, height: 0 }} />
                    <span style={{
                      position: 'absolute', inset: 0, background: 'var(--color-bg-tertiary)',
                      borderRadius: '12px', transition: 'background var(--transition-fast)',
                      border: '1px solid var(--color-border)',
                    }} />
                  </label>
                </div>
              ))}
            </div>

            <div className="glass-card" style={{ padding: '1.5rem' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1.25rem' }}>Blocked Users</h3>
              <p style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)', marginBottom: '1rem' }}>
                Manage users you&apos;ve blocked. They can&apos;t see your profile or content.
              </p>
              <button className="btn btn-secondary btn-sm">Manage Blocked Users</button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
