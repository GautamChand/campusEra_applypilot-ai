'use client';

import { useState, useEffect, useRef, FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { postsAPI, usersAPI, notificationsAPI, clearTokens } from '@/lib/api';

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

interface User {
  id: string;
  username: string;
  email: string;
  profile?: {
    display_name?: string;
    avatar_url?: string;
    campus?: string;
  };
}

export default function FeedPage() {
  const router = useRouter();
  const [posts, setPosts] = useState<Post[]>([]);
  const [user, setUser] = useState<User | null>(null);
  const [newPostContent, setNewPostContent] = useState('');
  const [loading, setLoading] = useState(true);
  const [posting, setPosting] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [selectedImages, setSelectedImages] = useState<File[]>([]);
  const [imagePreviews, setImagePreviews] = useState<string[]>([]);
  const imageInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const storedUser = localStorage.getItem('ht_user');
    if (!storedUser) {
      router.push('/login');
      return;
    }
    setUser(JSON.parse(storedUser));
    loadFeed();
    loadNotificationCount();
  }, []);

  const loadFeed = async () => {
    try {
      const { data } = await postsAPI.getFeed();
      setPosts(data.posts);
    } catch (err) {
      console.error('Failed to load feed:', err);
    } finally {
      setLoading(false);
    }
  };

  const loadNotificationCount = async () => {
    try {
      const { data } = await notificationsAPI.list();
      setUnreadCount(data.unread_count);
    } catch (err) {
      // Silently fail
    }
  };

  const handleCreatePost = async (e: FormEvent) => {
    e.preventDefault();
    if (!newPostContent.trim() && selectedImages.length === 0) return;
    setPosting(true);

    try {
      if (selectedImages.length > 0) {
        // Use FormData for image upload
        const formData = new FormData();
        formData.append('content', newPostContent);
        selectedImages.forEach(img => formData.append('images', img));
        const { data } = await postsAPI.createWithImages(formData);
        setPosts(prev => [data, ...prev]);
      } else {
        const { data } = await postsAPI.create(newPostContent);
        setPosts(prev => [data, ...prev]);
      }
      setNewPostContent('');
      setSelectedImages([]);
      setImagePreviews([]);
    } catch (err) {
      console.error('Failed to create post:', err);
    } finally {
      setPosting(false);
    }
  };

  const handleImageSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    // Limit to 4 images
    const newFiles = [...selectedImages, ...files].slice(0, 4);
    setSelectedImages(newFiles);
    // Generate previews
    const previews = newFiles.map(f => URL.createObjectURL(f));
    setImagePreviews(previews);
  };

  const removeImage = (index: number) => {
    setSelectedImages(prev => prev.filter((_, i) => i !== index));
    setImagePreviews(prev => prev.filter((_, i) => i !== index));
  };

  const handleLike = async (postId: string, isLiked: boolean) => {
    try {
      if (isLiked) {
        await postsAPI.unlike(postId);
      } else {
        await postsAPI.like(postId);
      }
      setPosts(prev => prev.map(p =>
        p.id === postId
          ? { ...p, is_liked: !isLiked, likes_count: isLiked ? p.likes_count - 1 : p.likes_count + 1 }
          : p
      ));
    } catch (err) {
      console.error('Failed to toggle like:', err);
    }
  };

  const handleSave = async (postId: string, isSaved: boolean) => {
    try {
      if (isSaved) {
        await postsAPI.unsave(postId);
      } else {
        await postsAPI.save(postId);
      }
      setPosts(prev => prev.map(p =>
        p.id === postId ? { ...p, is_saved: !isSaved } : p
      ));
    } catch (err) {
      console.error('Failed to toggle save:', err);
    }
  };

  const handleLogout = () => {
    clearTokens();
    router.push('/login');
  };

  const formatTimeAgo = (dateStr: string) => {
    const now = new Date();
    const date = new Date(dateStr);
    const seconds = Math.floor((now.getTime() - date.getTime()) / 1000);
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`;
    return `${Math.floor(seconds / 86400)}d`;
  };

  const getInitials = (name?: string) => {
    if (!name) return '?';
    return name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Top Navigation */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div className="container" style={{
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          height: '56px', maxWidth: '800px',
        }}>
          <Link href="/feed" style={{
            display: 'flex', alignItems: 'center', gap: '0.625rem', textDecoration: 'none',
          }}>
            <div style={{
              width: '32px', height: '32px', borderRadius: '8px',
              background: 'var(--gradient-primary)', display: 'flex',
              alignItems: 'center', justifyContent: 'center',
              fontSize: '0.875rem', fontWeight: '800', color: 'white',
            }}>
              H
            </div>
            <span style={{
              fontSize: '1.0625rem', fontWeight: '800',
              background: 'var(--gradient-primary)', WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}>
              Hill Talks
            </span>
          </Link>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.375rem' }}>
            <Link href="/messages" className="btn btn-ghost btn-icon" title="Messages">
              💬
            </Link>
            <Link href="/notifications" className="btn btn-ghost btn-icon" title="Notifications" style={{ position: 'relative' }}>
              🔔
              {unreadCount > 0 && (
                <span style={{
                  position: 'absolute', top: '2px', right: '2px',
                  width: '16px', height: '16px', borderRadius: '50%',
                  background: 'var(--color-accent-red)', color: 'white',
                  fontSize: '0.625rem', fontWeight: '700',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </Link>
            <button onClick={handleLogout} className="btn btn-ghost btn-icon" title="Logout">
              🚪
            </button>
          </div>
        </div>
      </nav>

      {/* Feed Content */}
      <main style={{ paddingTop: '72px', paddingBottom: '2rem', maxWidth: '800px', margin: '0 auto' }}>
        <div className="container" style={{ display: 'grid', gridTemplateColumns: '1fr 200px', gap: '1.25rem' }}>
          <div>

          {/* Create Post */}
          <div className="glass-card animate-fade-in" style={{ padding: '1.25rem', marginBottom: '1.25rem' }}>
            <form onSubmit={handleCreatePost}>
              <div style={{ display: 'flex', gap: '0.75rem' }}>
                <div className="avatar avatar-placeholder" style={{
                  width: '40px', height: '40px', borderRadius: '50%', flexShrink: 0,
                  background: 'var(--gradient-primary)', display: 'flex',
                  alignItems: 'center', justifyContent: 'center',
                  fontSize: '0.875rem', fontWeight: '700', color: 'white',
                }}>
                  {getInitials(user?.profile?.display_name || user?.username)}
                </div>
                <textarea
                  className="textarea"
                  placeholder="What's happening on campus?"
                  value={newPostContent}
                  onChange={(e) => setNewPostContent(e.target.value)}
                  style={{ minHeight: '3.5rem', border: 'none', background: 'transparent', resize: 'none' }}
                />
              </div>

              {/* Image Previews */}
              {imagePreviews.length > 0 && (
                <div style={{
                  display: 'grid', gridTemplateColumns: imagePreviews.length > 1 ? '1fr 1fr' : '1fr',
                  gap: '0.5rem', margin: '0.75rem 0', borderRadius: 'var(--radius-md)', overflow: 'hidden',
                }}>
                  {imagePreviews.map((preview, i) => (
                    <div key={i} style={{ position: 'relative' }}>
                      <img src={preview} alt={`Preview ${i + 1}`} style={{
                        width: '100%', height: imagePreviews.length > 1 ? '140px' : '200px',
                        objectFit: 'cover', borderRadius: 'var(--radius-sm)',
                      }} />
                      <button type="button" onClick={() => removeImage(i)} style={{
                        position: 'absolute', top: '4px', right: '4px',
                        width: '24px', height: '24px', borderRadius: '50%',
                        background: 'rgba(0,0,0,0.7)', color: 'white', border: 'none',
                        cursor: 'pointer', fontSize: '0.75rem', display: 'flex',
                        alignItems: 'center', justifyContent: 'center',
                      }}>✕</button>
                    </div>
                  ))}
                </div>
              )}

              {/* Hidden file input */}
              <input
                ref={imageInputRef}
                type="file"
                accept="image/*"
                multiple
                style={{ display: 'none' }}
                onChange={handleImageSelect}
              />

              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                marginTop: '0.75rem', paddingTop: '0.75rem',
                borderTop: '1px solid var(--color-border)',
              }}>
                <div style={{ display: 'flex', gap: '0.25rem' }}>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    title="Add image"
                    onClick={() => imageInputRef.current?.click()}
                    style={{ color: selectedImages.length > 0 ? 'var(--color-accent-blue)' : undefined }}
                  >
                    📷 {selectedImages.length > 0 ? `(${selectedImages.length})` : ''}
                  </button>
                  <button type="button" className="btn btn-ghost btn-sm" title="Add hashtag">#️⃣</button>
                  <button type="button" className="btn btn-ghost btn-sm" title="Mention">@</button>
                </div>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={(!newPostContent.trim() && selectedImages.length === 0) || posting}
                >
                  {posting ? 'Posting...' : 'Post'}
                </button>
              </div>
            </form>
          </div>

          {/* Posts */}
          {loading ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {[1, 2, 3].map(i => (
                <div key={i} className="glass-card" style={{ padding: '1.25rem' }}>
                  <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '1rem' }}>
                    <div className="skeleton" style={{ width: '40px', height: '40px', borderRadius: '50%' }} />
                    <div>
                      <div className="skeleton" style={{ width: '120px', height: '14px', marginBottom: '6px' }} />
                      <div className="skeleton" style={{ width: '80px', height: '12px' }} />
                    </div>
                  </div>
                  <div className="skeleton" style={{ width: '100%', height: '14px', marginBottom: '8px' }} />
                  <div className="skeleton" style={{ width: '75%', height: '14px' }} />
                </div>
              ))}
            </div>
          ) : posts.length === 0 ? (
            <div className="glass-card" style={{
              padding: '3rem', textAlign: 'center',
            }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📝</div>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>
                No posts yet
              </h3>
              <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>
                Follow some people or create your first post to get started!
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {posts.map((post, index) => (
                <article key={post.id} className="glass-card" style={{
                  padding: '1.25rem',
                  animation: `fadeIn 0.4s ease-out ${index * 0.05}s both`,
                }}>
                  {/* Post Header */}
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.75rem' }}>
                    <div className="avatar avatar-placeholder" style={{
                      width: '40px', height: '40px', borderRadius: '50%',
                      background: 'var(--gradient-secondary)', display: 'flex',
                      alignItems: 'center', justifyContent: 'center',
                      fontSize: '0.8125rem', fontWeight: '700', color: 'white',
                    }}>
                      {getInitials(post.author.display_name || post.author.username)}
                    </div>
                    <div>
                      <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>
                        {post.author.display_name || post.author.username}
                      </div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                        @{post.author.username} · {formatTimeAgo(post.created_at)}
                      </div>
                    </div>
                  </div>

                  {/* Post Content */}
                  <p style={{ fontSize: '0.9375rem', lineHeight: '1.6', marginBottom: '0.75rem', whiteSpace: 'pre-wrap' }}>
                    {post.content}
                  </p>

                  {/* Hashtags */}
                  {post.hashtags.length > 0 && (
                    <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
                      {post.hashtags.map(tag => (
                        <span key={tag} className="badge badge-blue" style={{ fontSize: '0.6875rem' }}>
                          #{tag}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Post Images */}
                  {post.images.length > 0 && (
                    <div style={{
                      borderRadius: 'var(--radius-md)', overflow: 'hidden',
                      marginBottom: '0.75rem',
                      display: 'grid',
                      gridTemplateColumns: post.images.length > 1 ? '1fr 1fr' : '1fr',
                      gap: '2px',
                    }}>
                      {post.images.map(img => (
                        <img
                          key={img.id}
                          src={img.image_url}
                          alt="Post image"
                          style={{ width: '100%', height: post.images.length > 1 ? '200px' : '300px', objectFit: 'cover' }}
                        />
                      ))}
                    </div>
                  )}

                  {/* Post Actions */}
                  <div style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    paddingTop: '0.625rem', borderTop: '1px solid var(--color-border)',
                  }}>
                    <div style={{ display: 'flex', gap: '0.125rem' }}>
                      <button
                        onClick={() => handleLike(post.id, post.is_liked)}
                        className="btn btn-ghost btn-sm"
                        style={{ color: post.is_liked ? 'var(--color-accent-red)' : 'var(--color-text-muted)' }}
                      >
                        {post.is_liked ? '❤️' : '🤍'} {post.likes_count || ''}
                      </button>
                      <button className="btn btn-ghost btn-sm" style={{ color: 'var(--color-text-muted)' }}>
                        💬 {post.comments_count || ''}
                      </button>
                      <button className="btn btn-ghost btn-sm" style={{ color: 'var(--color-text-muted)' }}>
                        🔄 {post.share_count || ''}
                      </button>
                    </div>
                    <button
                      onClick={() => handleSave(post.id, post.is_saved)}
                      className="btn btn-ghost btn-sm"
                      style={{ color: post.is_saved ? 'var(--color-accent-amber)' : 'var(--color-text-muted)' }}
                    >
                      {post.is_saved ? '⭐' : '☆'}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
          </div>

          {/* Sidebar Navigation */}
          <aside style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', paddingTop: '0.25rem', position: 'sticky', top: '72px', alignSelf: 'start' }}>
            <div className="glass-card" style={{ padding: '0.75rem' }}>
              <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.5rem', paddingLeft: '0.5rem' }}>
                Navigate
              </div>
              {[
                { href: '/jobs', icon: '💼', label: 'Jobs Board' },
                { href: '/agent', icon: '🤖', label: 'AI Job Agent' },
                { href: '/resume', icon: '📄', label: 'My Resumes' },
                { href: '/messages', icon: '💬', label: 'Messages' },
                { href: '/notifications', icon: '🔔', label: 'Notifications' },
                { href: '/settings', icon: '⚙️', label: 'Settings' },
                { href: '/admin', icon: '🛡️', label: 'Admin Panel' },
              ].map(item => (
                <Link key={item.href} href={item.href} style={{
                  display: 'flex', alignItems: 'center', gap: '0.625rem',
                  padding: '0.5rem', borderRadius: 'var(--radius-sm)',
                  textDecoration: 'none', color: 'var(--color-text-secondary)',
                  fontSize: '0.8125rem', transition: 'all 0.15s ease',
                }}
                  onMouseEnter={e => { e.currentTarget.style.background = 'rgba(255,255,255,0.04)'; e.currentTarget.style.color = 'var(--color-text-primary)'; }}
                  onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--color-text-secondary)'; }}
                >
                  <span style={{ fontSize: '1rem' }}>{item.icon}</span>
                  {item.label}
                </Link>
              ))}
            </div>

            {/* Quick Info */}
            <div className="glass-card" style={{ padding: '0.75rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', lineHeight: '1.5' }}>
                <strong style={{ color: 'var(--color-text-secondary)' }}>Hill Talks</strong> — The campus app for GEHU students.
              </div>
            </div>
          </aside>
        </div>
      </main>
    </div>
  );
}
