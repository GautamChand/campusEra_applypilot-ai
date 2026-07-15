'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { usersAPI, postsAPI } from '@/lib/api';

interface UserProfile {
  id: string;
  email: string;
  username: string;
  role: string;
  is_verified: boolean;
  is_email_verified: boolean;
  followers_count: number;
  following_count: number;
  created_at: string;
  profile?: {
    id: string;
    display_name?: string;
    bio?: string;
    avatar_url?: string;
    cover_url?: string;
    campus?: string;
    department?: string;
    year?: string;
    website?: string;
    location?: string;
  };
}

interface Post {
  id: string;
  author: { id: string; username: string; display_name?: string; avatar_url?: string };
  content: string;
  images: { id: string; image_url: string; order: number }[];
  hashtags: string[];
  likes_count: number;
  comments_count: number;
  share_count: number;
  is_liked: boolean;
  is_saved: boolean;
  created_at: string;
}

export default function ProfilePage() {
  const router = useRouter();
  const params = useParams();
  const userId = params.id as string;

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [posts, setPosts] = useState<Post[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<'posts' | 'followers' | 'following'>('posts');
  const [isOwnProfile, setIsOwnProfile] = useState(false);
  const [isFollowing, setIsFollowing] = useState(false);
  const [followList, setFollowList] = useState<any[]>([]);
  const [followLoading, setFollowLoading] = useState(false);

  useEffect(() => {
    loadProfile();
  }, [userId]);

  useEffect(() => {
    if (activeTab === 'followers') loadFollowers();
    else if (activeTab === 'following') loadFollowing();
  }, [activeTab, userId]);

  const loadProfile = async () => {
    setLoading(true);
    try {
      const currentUser = JSON.parse(localStorage.getItem('ht_user') || '{}');
      const targetId = userId || currentUser.id;

      if (targetId === currentUser.id) {
        setIsOwnProfile(true);
        const { data } = await usersAPI.getMe();
        setProfile(data);
      } else {
        const { data } = await usersAPI.getUser(targetId);
        setProfile(data);
        // Check if following
        try {
          const followersRes = await usersAPI.getFollowers(targetId);
          const isF = followersRes.data.users.some((u: any) => u.id === currentUser.id);
          setIsFollowing(isF);
        } catch { /* ignore */ }
      }
    } catch (err) {
      console.error('Failed to load profile:', err);
    } finally {
      setLoading(false);
    }
  };

  const loadFollowers = async () => {
    setFollowLoading(true);
    try {
      const { data } = await usersAPI.getFollowers(profile?.id || userId);
      setFollowList(data.users);
    } catch { /* ignore */ }
    setFollowLoading(false);
  };

  const loadFollowing = async () => {
    setFollowLoading(true);
    try {
      const { data } = await usersAPI.getFollowing(profile?.id || userId);
      setFollowList(data.users);
    } catch { /* ignore */ }
    setFollowLoading(false);
  };

  const handleFollow = async () => {
    if (!profile) return;
    try {
      if (isFollowing) {
        await usersAPI.unfollow(profile.id);
        setIsFollowing(false);
        setProfile(p => p ? { ...p, followers_count: p.followers_count - 1 } : p);
      } else {
        await usersAPI.follow(profile.id);
        setIsFollowing(true);
        setProfile(p => p ? { ...p, followers_count: p.followers_count + 1 } : p);
      }
    } catch (err) {
      console.error('Follow action failed:', err);
    }
  };

  const getInitials = (name?: string) => {
    if (!name) return '?';
    return name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
  };

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  };

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', paddingTop: '64px' }}>
        <div style={{ maxWidth: '700px', margin: '0 auto', padding: '0 1.5rem' }}>
          {/* Skeleton cover */}
          <div className="skeleton" style={{ width: '100%', height: '200px', borderRadius: 'var(--radius-lg)', marginBottom: '1.5rem' }} />
          <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-end', marginBottom: '1.5rem' }}>
            <div className="skeleton" style={{ width: '96px', height: '96px', borderRadius: '50%', marginTop: '-48px' }} />
            <div>
              <div className="skeleton" style={{ width: '160px', height: '20px', marginBottom: '8px' }} />
              <div className="skeleton" style={{ width: '100px', height: '14px' }} />
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!profile) {
    return (
      <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
          <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔍</div>
          <h2>User not found</h2>
          <Link href="/feed" className="btn btn-primary" style={{ marginTop: '1rem' }}>Back to Feed</Link>
        </div>
      </div>
    );
  }

  const displayName = profile.profile?.display_name || profile.username;

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Top Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', height: '56px', maxWidth: '700px', margin: '0 auto', padding: '0 1.5rem' }}>
          <button onClick={() => router.back()} className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</button>
          <div>
            <div style={{ fontWeight: '700', fontSize: '1rem' }}>{displayName}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>@{profile.username}</div>
          </div>
        </div>
      </nav>

      <main style={{ paddingTop: '56px', maxWidth: '700px', margin: '0 auto' }}>
        {/* Cover Image */}
        <div style={{
          width: '100%', height: '200px',
          background: profile.profile?.cover_url
            ? `url(${profile.profile.cover_url}) center/cover`
            : 'linear-gradient(135deg, #1e3a5f 0%, #2d1b69 50%, #1a1145 100%)',
          position: 'relative',
        }}>
          {/* Overlay pattern */}
          <div style={{
            position: 'absolute', inset: 0,
            background: 'radial-gradient(circle at 30% 50%, rgba(59,130,246,0.15) 0%, transparent 60%)',
          }} />
        </div>

        {/* Profile Info */}
        <div style={{ padding: '0 1.5rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '1rem' }}>
            {/* Avatar */}
            <div style={{
              width: '96px', height: '96px', borderRadius: '50%',
              border: '4px solid var(--color-bg-primary)', marginTop: '-48px',
              background: profile.profile?.avatar_url
                ? `url(${profile.profile.avatar_url}) center/cover`
                : 'var(--gradient-primary)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: '2rem', fontWeight: '800', color: 'white',
              position: 'relative', zIndex: 2,
            }}>
              {!profile.profile?.avatar_url && getInitials(displayName)}
            </div>

            {/* Action Buttons */}
            <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.75rem' }}>
              {isOwnProfile ? (
                <Link href="/settings" className="btn btn-secondary btn-sm">Edit Profile</Link>
              ) : (
                <>
                  <button onClick={handleFollow} className={`btn btn-sm ${isFollowing ? 'btn-secondary' : 'btn-primary'}`}>
                    {isFollowing ? 'Following' : 'Follow'}
                  </button>
                  <Link href={`/messages?user=${profile.id}`} className="btn btn-secondary btn-sm">Message</Link>
                </>
              )}
            </div>
          </div>

          {/* Name & Username */}
          <h1 style={{ fontSize: '1.375rem', fontWeight: '800', marginBottom: '0.125rem' }}>
            {displayName}
            {profile.is_verified && <span style={{ color: 'var(--color-accent-blue)', marginLeft: '0.375rem' }}>✓</span>}
          </h1>
          <p style={{ fontSize: '0.875rem', color: 'var(--color-text-muted)', marginBottom: '0.75rem' }}>
            @{profile.username}
          </p>

          {/* Bio */}
          {profile.profile?.bio && (
            <p style={{ fontSize: '0.9375rem', lineHeight: '1.6', marginBottom: '0.75rem' }}>
              {profile.profile.bio}
            </p>
          )}

          {/* Meta Info */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem', fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
            {profile.profile?.campus && (
              <span>📍 {profile.profile.campus}</span>
            )}
            {profile.profile?.department && (
              <span>🎓 {profile.profile.department}</span>
            )}
            {profile.profile?.year && (
              <span>📅 {profile.profile.year}</span>
            )}
            {profile.profile?.website && (
              <a href={profile.profile.website} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--color-accent-blue)' }}>
                🔗 Website
              </a>
            )}
            <span>📆 Joined {formatDate(profile.created_at)}</span>
          </div>

          {/* Role Badge */}
          <div style={{ marginBottom: '1rem' }}>
            <span className={`badge ${profile.role === 'admin' ? 'badge-red' : profile.role === 'faculty' ? 'badge-purple' : profile.role === 'alumni' ? 'badge-amber' : 'badge-blue'}`}>
              {profile.role}
            </span>
          </div>

          {/* Stats */}
          <div style={{ display: 'flex', gap: '1.5rem', marginBottom: '1.25rem' }}>
            <button
              onClick={() => setActiveTab('followers')}
              className="btn btn-ghost"
              style={{ padding: 0, color: activeTab === 'followers' ? 'var(--color-text-primary)' : 'var(--color-text-secondary)' }}
            >
              <strong>{profile.followers_count}</strong>&nbsp;
              <span style={{ fontSize: '0.875rem' }}>Followers</span>
            </button>
            <button
              onClick={() => setActiveTab('following')}
              className="btn btn-ghost"
              style={{ padding: 0, color: activeTab === 'following' ? 'var(--color-text-primary)' : 'var(--color-text-secondary)' }}
            >
              <strong>{profile.following_count}</strong>&nbsp;
              <span style={{ fontSize: '0.875rem' }}>Following</span>
            </button>
          </div>

          {/* Tabs */}
          <div style={{
            display: 'flex', borderBottom: '1px solid var(--color-border)', marginBottom: '1.25rem',
          }}>
            {(['posts', 'followers', 'following'] as const).map(tab => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className="btn btn-ghost"
                style={{
                  flex: 1, borderRadius: 0, padding: '0.75rem',
                  borderBottom: activeTab === tab ? '2px solid var(--color-accent-blue)' : '2px solid transparent',
                  color: activeTab === tab ? 'var(--color-text-primary)' : 'var(--color-text-muted)',
                  fontWeight: activeTab === tab ? '600' : '400',
                  textTransform: 'capitalize',
                }}
              >
                {tab}
              </button>
            ))}
          </div>

          {/* Tab Content */}
          {activeTab === 'posts' && (
            <div style={{ paddingBottom: '2rem' }}>
              <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
                <div style={{ fontSize: '2.5rem', marginBottom: '0.75rem' }}>📝</div>
                <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.9375rem' }}>
                  {isOwnProfile ? "Your posts will appear here" : `@${profile.username}'s posts will appear here`}
                </p>
              </div>
            </div>
          )}

          {(activeTab === 'followers' || activeTab === 'following') && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', paddingBottom: '2rem' }}>
              {followLoading ? (
                [1, 2, 3].map(i => (
                  <div key={i} className="glass-card" style={{ padding: '1rem', display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                    <div className="skeleton" style={{ width: '44px', height: '44px', borderRadius: '50%' }} />
                    <div>
                      <div className="skeleton" style={{ width: '120px', height: '14px', marginBottom: '4px' }} />
                      <div className="skeleton" style={{ width: '80px', height: '12px' }} />
                    </div>
                  </div>
                ))
              ) : followList.length === 0 ? (
                <div className="glass-card" style={{ padding: '2.5rem', textAlign: 'center' }}>
                  <p style={{ color: 'var(--color-text-secondary)' }}>No {activeTab} yet</p>
                </div>
              ) : (
                followList.map((u: any) => (
                  <Link key={u.id} href={`/profile/${u.id}`} className="glass-card" style={{
                    padding: '0.875rem 1rem', display: 'flex', alignItems: 'center', gap: '0.75rem',
                    textDecoration: 'none', color: 'inherit',
                  }}>
                    <div style={{
                      width: '44px', height: '44px', borderRadius: '50%', flexShrink: 0,
                      background: u.avatar_url ? `url(${u.avatar_url}) center/cover` : 'var(--gradient-secondary)',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      fontSize: '0.875rem', fontWeight: '700', color: 'white',
                    }}>
                      {!u.avatar_url && getInitials(u.display_name || u.username)}
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>{u.display_name || u.username}</div>
                      <div style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>@{u.username}</div>
                    </div>
                    {u.is_following !== undefined && (
                      <span className={`badge ${u.is_following ? 'badge-blue' : 'badge-purple'}`}>
                        {u.is_following ? 'Following' : 'Follow'}
                      </span>
                    )}
                  </Link>
                ))
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
