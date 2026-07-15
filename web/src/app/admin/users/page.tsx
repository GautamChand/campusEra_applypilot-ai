'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { adminAPI } from '@/lib/api';

interface AdminUser {
  id: string;
  email: string;
  username: string;
  role: string;
  is_active: boolean;
  is_verified: boolean;
  is_email_verified: boolean;
  created_at: string;
  last_login?: string;
}

export default function AdminUsersPage() {
  const router = useRouter();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null);
  const [editRole, setEditRole] = useState('');
  const [editActive, setEditActive] = useState(true);

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (user.role !== 'admin' && user.role !== 'moderator') { router.push('/feed'); return; }
    loadUsers();
  }, [page, search]);

  const loadUsers = async () => {
    setLoading(true);
    try {
      const { data } = await adminAPI.listUsers(page, search || undefined);
      setUsers(data.users);
      setTotal(data.total);
    } catch (err) {
      console.error('Failed to load users:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleUpdate = async () => {
    if (!editingUser) return;
    try {
      await adminAPI.updateUser(editingUser.id, {
        role: editRole !== editingUser.role ? editRole : undefined,
        is_active: editActive !== editingUser.is_active ? editActive : undefined,
      });
      setEditingUser(null);
      loadUsers();
    } catch (err) {
      console.error('Failed to update user:', err);
    }
  };

  const handleDelete = async (userId: string) => {
    if (!confirm('Are you sure you want to delete this user? This action cannot be undone.')) return;
    try {
      await adminAPI.deleteUser(userId);
      loadUsers();
    } catch (err) {
      console.error('Failed to delete user:', err);
    }
  };

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  };

  const roleColors: Record<string, string> = {
    admin: 'badge-red', moderator: 'badge-purple', faculty: 'badge-amber',
    alumni: 'badge-green', student: 'badge-blue', parent: 'badge-blue',
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', height: '56px', maxWidth: '1000px', margin: '0 auto', padding: '0 1.5rem' }}>
          <Link href="/admin" className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</Link>
          <h1 style={{ fontSize: '1.125rem', fontWeight: '700', flex: 1 }}>User Management</h1>
          <span className="badge badge-blue">{total} users</span>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '1000px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Search */}
        <div style={{ marginBottom: '1.25rem' }}>
          <input
            className="input"
            placeholder="Search by username or email..."
            value={search}
            onChange={e => { setSearch(e.target.value); setPage(1); }}
            style={{ maxWidth: '400px' }}
          />
        </div>

        {/* Users Table */}
        <div className="glass-card" style={{ overflow: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.875rem' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-border)' }}>
                <th style={{ padding: '0.875rem 1rem', textAlign: 'left', color: 'var(--color-text-muted)', fontWeight: '600', fontSize: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>User</th>
                <th style={{ padding: '0.875rem 1rem', textAlign: 'left', color: 'var(--color-text-muted)', fontWeight: '600', fontSize: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Role</th>
                <th style={{ padding: '0.875rem 1rem', textAlign: 'left', color: 'var(--color-text-muted)', fontWeight: '600', fontSize: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em' }} className="hide-mobile">Status</th>
                <th style={{ padding: '0.875rem 1rem', textAlign: 'left', color: 'var(--color-text-muted)', fontWeight: '600', fontSize: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em' }} className="hide-mobile">Joined</th>
                <th style={{ padding: '0.875rem 1rem', textAlign: 'right', color: 'var(--color-text-muted)', fontWeight: '600', fontSize: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                [1, 2, 3, 4, 5].map(i => (
                  <tr key={i} style={{ borderBottom: '1px solid var(--glass-border)' }}>
                    <td style={{ padding: '0.875rem 1rem' }}><div className="skeleton" style={{ width: '150px', height: '14px' }} /></td>
                    <td style={{ padding: '0.875rem 1rem' }}><div className="skeleton" style={{ width: '60px', height: '20px', borderRadius: '999px' }} /></td>
                    <td style={{ padding: '0.875rem 1rem' }} className="hide-mobile"><div className="skeleton" style={{ width: '60px', height: '14px' }} /></td>
                    <td style={{ padding: '0.875rem 1rem' }} className="hide-mobile"><div className="skeleton" style={{ width: '80px', height: '14px' }} /></td>
                    <td style={{ padding: '0.875rem 1rem' }} />
                  </tr>
                ))
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ padding: '3rem', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                    No users found
                  </td>
                </tr>
              ) : (
                users.map(user => (
                  <tr key={user.id} style={{ borderBottom: '1px solid var(--glass-border)', transition: 'background var(--transition-fast)' }}
                    onMouseEnter={e => (e.currentTarget.style.background = 'rgba(59,130,246,0.03)')}
                    onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
                  >
                    <td style={{ padding: '0.875rem 1rem' }}>
                      <div style={{ fontWeight: '600' }}>@{user.username}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>{user.email}</div>
                    </td>
                    <td style={{ padding: '0.875rem 1rem' }}>
                      <span className={`badge ${roleColors[user.role] || 'badge-blue'}`}>{user.role}</span>
                    </td>
                    <td style={{ padding: '0.875rem 1rem' }} className="hide-mobile">
                      <div style={{ display: 'flex', gap: '0.375rem', alignItems: 'center' }}>
                        <div style={{
                          width: '6px', height: '6px', borderRadius: '50%',
                          background: user.is_active ? 'var(--color-accent-emerald)' : 'var(--color-accent-red)',
                        }} />
                        <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>
                          {user.is_active ? 'Active' : 'Disabled'}
                        </span>
                      </div>
                    </td>
                    <td style={{ padding: '0.875rem 1rem', fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} className="hide-mobile">
                      {formatDate(user.created_at)}
                    </td>
                    <td style={{ padding: '0.875rem 1rem', textAlign: 'right' }}>
                      <div style={{ display: 'flex', gap: '0.375rem', justifyContent: 'flex-end' }}>
                        <button
                          onClick={() => { setEditingUser(user); setEditRole(user.role); setEditActive(user.is_active); }}
                          className="btn btn-ghost btn-sm"
                          style={{ fontSize: '0.75rem' }}
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleDelete(user.id)}
                          className="btn btn-ghost btn-sm"
                          style={{ color: 'var(--color-accent-red)', fontSize: '0.75rem' }}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {total > 20 && (
          <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button onClick={() => setPage(p => Math.max(1, p - 1))} className="btn btn-secondary btn-sm" disabled={page === 1}>Previous</button>
            <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', alignSelf: 'center' }}>
              Page {page} of {Math.ceil(total / 20)}
            </span>
            <button onClick={() => setPage(p => p + 1)} className="btn btn-secondary btn-sm" disabled={page * 20 >= total}>Next</button>
          </div>
        )}

        {/* Edit Modal */}
        {editingUser && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            padding: '1.5rem',
          }} onClick={(e) => { if (e.target === e.currentTarget) setEditingUser(null); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '400px', padding: '2rem' }}>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '1.25rem' }}>
                Edit @{editingUser.username}
              </h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div>
                  <label className="input-label">Role</label>
                  <select className="input" value={editRole} onChange={e => setEditRole(e.target.value)} style={{ cursor: 'pointer' }}>
                    <option value="student">Student</option>
                    <option value="faculty">Faculty</option>
                    <option value="alumni">Alumni</option>
                    <option value="parent">Parent</option>
                    <option value="moderator">Moderator</option>
                    <option value="admin">Admin</option>
                  </select>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.875rem', fontWeight: '500' }}>Account Active</span>
                  <button
                    onClick={() => setEditActive(!editActive)}
                    className={`btn btn-sm ${editActive ? 'btn-primary' : 'btn-secondary'}`}
                  >
                    {editActive ? 'Active' : 'Disabled'}
                  </button>
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem', justifyContent: 'flex-end' }}>
                <button onClick={() => setEditingUser(null)} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleUpdate} className="btn btn-primary btn-sm">Save Changes</button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
