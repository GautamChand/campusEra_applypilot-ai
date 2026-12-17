'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { jobsAPI } from '@/lib/api';

interface Job {
  id: string;
  title: string;
  company: string;
  location?: string;
  job_type: string;
  category: string;
  salary_min?: number;
  salary_max?: number;
  required_skills: string[];
  campus?: string;
  is_remote: boolean;
  views_count: number;
  applications_count: number;
  deadline?: string;
  created_at: string;
}

const JOB_TYPES = [
  { value: '', label: 'All Types' },
  { value: 'full_time', label: 'Full Time' },
  { value: 'part_time', label: 'Part Time' },
  { value: 'internship', label: 'Internship' },
  { value: 'contract', label: 'Contract' },
  { value: 'freelance', label: 'Freelance' },
];

const CATEGORIES = [
  { value: '', label: 'All Categories' },
  { value: 'engineering', label: '💻 Engineering' },
  { value: 'management', label: '📊 Management' },
  { value: 'design', label: '🎨 Design' },
  { value: 'marketing', label: '📱 Marketing' },
  { value: 'research', label: '🔬 Research' },
  { value: 'teaching', label: '📚 Teaching' },
  { value: 'government', label: '🏛️ Government' },
  { value: 'healthcare', label: '🏥 Healthcare' },
  { value: 'finance', label: '💰 Finance' },
  { value: 'other', label: '📋 Other' },
];

const CAMPUSES = ['', 'deemed', 'dehradun', 'bhimtal', 'haldwani'];

export default function JobsPage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [jobType, setJobType] = useState('');
  const [category, setCategory] = useState('');
  const [campus, setCampus] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newJob, setNewJob] = useState({
    title: '', company: '', description: '', location: '',
    job_type: 'full_time', category: 'engineering',
    salary_min: '', salary_max: '', required_skills: '',
    campus: '', is_remote: false, application_url: '',
  });

  useEffect(() => {
    loadJobs();
  }, [page, jobType, category, campus]);

  const loadJobs = async () => {
    setLoading(true);
    try {
      const params: any = { page };
      if (search) params.search = search;
      if (jobType) params.job_type = jobType;
      if (category) params.category = category;
      if (campus) params.campus = campus;
      const { data } = await jobsAPI.list(params);
      setJobs(data.jobs);
      setTotal(data.total);
      setHasMore(data.has_more);
    } catch (err) {
      console.error('Failed to load jobs:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadJobs();
  };

  const handleCreate = async () => {
    setCreating(true);
    try {
      const payload = {
        ...newJob,
        salary_min: newJob.salary_min ? parseInt(newJob.salary_min) : null,
        salary_max: newJob.salary_max ? parseInt(newJob.salary_max) : null,
        required_skills: newJob.required_skills ? newJob.required_skills.split(',').map(s => s.trim()).filter(Boolean) : [],
      };
      await jobsAPI.create(payload);
      setShowCreateModal(false);
      setNewJob({ title: '', company: '', description: '', location: '', job_type: 'full_time', category: 'engineering', salary_min: '', salary_max: '', required_skills: '', campus: '', is_remote: false, application_url: '' });
      loadJobs();
    } catch (err) {
      console.error('Failed to create job:', err);
    } finally {
      setCreating(false);
    }
  };

  const formatSalary = (min?: number, max?: number) => {
    if (!min && !max) return null;
    const fmt = (n: number) => n >= 100000 ? `₹${(n / 100000).toFixed(1)}L` : `₹${(n / 1000).toFixed(0)}K`;
    if (min && max) return `${fmt(min)} - ${fmt(max)}`;
    if (min) return `From ${fmt(min)}`;
    return `Up to ${fmt(max!)}`;
  };

  const formatDate = (dateStr: string) => {
    const d = new Date(dateStr);
    const now = new Date();
    const diff = Math.floor((now.getTime() - d.getTime()) / (1000 * 60 * 60 * 24));
    if (diff === 0) return 'Today';
    if (diff === 1) return 'Yesterday';
    if (diff < 7) return `${diff}d ago`;
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  const typeLabels: Record<string, { label: string; color: string }> = {
    full_time: { label: 'Full Time', color: 'badge-green' },
    part_time: { label: 'Part Time', color: 'badge-blue' },
    internship: { label: 'Internship', color: 'badge-purple' },
    contract: { label: 'Contract', color: 'badge-amber' },
    freelance: { label: 'Freelance', color: 'badge-red' },
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', height: '56px', maxWidth: '960px', margin: '0 auto', padding: '0 1.5rem' }}>
          <Link href="/feed" style={{ fontSize: '1.25rem', textDecoration: 'none' }}>←</Link>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flex: 1 }}>
            <span style={{ fontSize: '1.25rem' }}>💼</span>
            <h1 style={{ fontSize: '1.125rem', fontWeight: '700' }}>Jobs</h1>
          </div>
          <span style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>{total} listings</span>
          <button onClick={() => setShowCreateModal(true)} className="btn btn-primary btn-sm">+ Post Job</button>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '960px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Search */}
        <form onSubmit={handleSearch} style={{ marginBottom: '1rem' }}>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              className="input" type="text" placeholder="Search jobs, companies, skills..."
              value={search} onChange={e => setSearch(e.target.value)}
              style={{ flex: 1 }}
            />
            <button type="submit" className="btn btn-primary btn-sm">Search</button>
          </div>
        </form>

        {/* Filters */}
        <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.25rem', flexWrap: 'wrap' }}>
          <select className="input" value={jobType} onChange={e => { setJobType(e.target.value); setPage(1); }}
            style={{ width: 'auto', minWidth: '120px', fontSize: '0.8125rem' }}>
            {JOB_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>
          <select className="input" value={category} onChange={e => { setCategory(e.target.value); setPage(1); }}
            style={{ width: 'auto', minWidth: '140px', fontSize: '0.8125rem' }}>
            {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
          <select className="input" value={campus} onChange={e => { setCampus(e.target.value); setPage(1); }}
            style={{ width: 'auto', minWidth: '120px', fontSize: '0.8125rem' }}>
            <option value="">All Campuses</option>
            {CAMPUSES.filter(Boolean).map(c => <option key={c} value={c}>{c.charAt(0).toUpperCase() + c.slice(1)}</option>)}
          </select>
        </div>

        {/* Job Cards */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {loading ? (
            [1, 2, 3, 4].map(i => (
              <div key={i} className="glass-card" style={{ padding: '1.5rem' }}>
                <div className="skeleton" style={{ width: '60%', height: '16px', marginBottom: '8px' }} />
                <div className="skeleton" style={{ width: '40%', height: '13px', marginBottom: '12px' }} />
                <div className="skeleton" style={{ width: '100%', height: '40px', borderRadius: 'var(--radius-sm)' }} />
              </div>
            ))
          ) : jobs.length === 0 ? (
            <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔍</div>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>No jobs found</h3>
              <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>Try adjusting your filters or post a new job.</p>
            </div>
          ) : (
            jobs.map((job, i) => {
              const salary = formatSalary(job.salary_min, job.salary_max);
              const typeInfo = typeLabels[job.job_type] || { label: job.job_type, color: 'badge-blue' };
              return (
                <Link key={job.id} href={`/jobs/${job.id}`} style={{ textDecoration: 'none', color: 'inherit' }}>
                  <div className="glass-card" style={{
                    padding: '1.25rem', cursor: 'pointer', transition: 'all 0.2s ease',
                    animation: `fadeIn 0.3s ease-out ${i * 0.04}s both`,
                  }}
                    onMouseEnter={e => (e.currentTarget.style.borderColor = 'rgba(139,92,246,0.3)')}
                    onMouseLeave={e => (e.currentTarget.style.borderColor = 'var(--glass-border)')}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.625rem' }}>
                      <div>
                        <h3 style={{ fontSize: '1.0625rem', fontWeight: '700', marginBottom: '4px' }}>{job.title}</h3>
                        <div style={{ fontSize: '0.875rem', color: 'var(--color-text-secondary)' }}>
                          {job.company}
                          {job.location && <span> · 📍 {job.location}</span>}
                          {job.is_remote && <span> · 🌐 Remote</span>}
                        </div>
                      </div>
                      <div style={{ display: 'flex', gap: '0.375rem', flexShrink: 0 }}>
                        <span className={`badge ${typeInfo.color}`} style={{ fontSize: '0.6875rem' }}>{typeInfo.label}</span>
                      </div>
                    </div>

                    {/* Skills */}
                    {job.required_skills.length > 0 && (
                      <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
                        {job.required_skills.slice(0, 6).map(skill => (
                          <span key={skill} style={{
                            fontSize: '0.6875rem', padding: '2px 8px', borderRadius: '4px',
                            background: 'rgba(139,92,246,0.08)', color: 'var(--color-accent-purple)',
                            border: '1px solid rgba(139,92,246,0.15)',
                          }}>{skill}</span>
                        ))}
                        {job.required_skills.length > 6 && (
                          <span style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', alignSelf: 'center' }}>+{job.required_skills.length - 6} more</span>
                        )}
                      </div>
                    )}

                    {/* Footer */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                      <div style={{ display: 'flex', gap: '1rem' }}>
                        {salary && <span style={{ color: 'var(--color-accent-emerald)', fontWeight: '600' }}>{salary}</span>}
                        <span>👁 {job.views_count}</span>
                        <span>📝 {job.applications_count} applied</span>
                      </div>
                      <span>{formatDate(job.created_at)}</span>
                    </div>

                    {job.deadline && new Date(job.deadline) > new Date() && (
                      <div style={{ marginTop: '0.5rem', fontSize: '0.6875rem', color: 'var(--color-accent-amber)' }}>
                        ⏰ Deadline: {new Date(job.deadline).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}
                      </div>
                    )}
                  </div>
                </Link>
              );
            })
          )}
        </div>

        {/* Pagination */}
        {total > 20 && (
          <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', marginTop: '1.5rem' }}>
            <button onClick={() => setPage(p => Math.max(1, p - 1))} className="btn btn-secondary btn-sm" disabled={page === 1}>Previous</button>
            <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', alignSelf: 'center' }}>Page {page}</span>
            <button onClick={() => setPage(p => p + 1)} className="btn btn-secondary btn-sm" disabled={!hasMore}>Next</button>
          </div>
        )}

        {/* Create Job Modal */}
        {showCreateModal && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem',
            overflowY: 'auto',
          }} onClick={e => { if (e.target === e.currentTarget) setShowCreateModal(false); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '520px', padding: '2rem', maxHeight: '85vh', overflowY: 'auto' }}>
              <h3 style={{ fontSize: '1.25rem', fontWeight: '700', marginBottom: '1.25rem' }}>Post a Job</h3>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.875rem' }}>
                <div>
                  <label className="input-label">Job Title *</label>
                  <input className="input" placeholder="e.g. Frontend Developer Intern" value={newJob.title}
                    onChange={e => setNewJob(p => ({ ...p, title: e.target.value }))} />
                </div>
                <div>
                  <label className="input-label">Company *</label>
                  <input className="input" placeholder="e.g. Tech Corp" value={newJob.company}
                    onChange={e => setNewJob(p => ({ ...p, company: e.target.value }))} />
                </div>
                <div>
                  <label className="input-label">Description *</label>
                  <textarea className="textarea" placeholder="Job description, responsibilities..." rows={4}
                    value={newJob.description} onChange={e => setNewJob(p => ({ ...p, description: e.target.value }))} />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div>
                    <label className="input-label">Type</label>
                    <select className="input" value={newJob.job_type} onChange={e => setNewJob(p => ({ ...p, job_type: e.target.value }))}>
                      {JOB_TYPES.filter(t => t.value).map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="input-label">Category</label>
                    <select className="input" value={newJob.category} onChange={e => setNewJob(p => ({ ...p, category: e.target.value }))}>
                      {CATEGORIES.filter(c => c.value).map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
                    </select>
                  </div>
                </div>
                <div>
                  <label className="input-label">Location</label>
                  <input className="input" placeholder="e.g. Dehradun, India" value={newJob.location}
                    onChange={e => setNewJob(p => ({ ...p, location: e.target.value }))} />
                </div>
                <div>
                  <label className="input-label">Required Skills (comma-separated)</label>
                  <input className="input" placeholder="Python, React, SQL" value={newJob.required_skills}
                    onChange={e => setNewJob(p => ({ ...p, required_skills: e.target.value }))} />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                  <div>
                    <label className="input-label">Min Salary (₹)</label>
                    <input className="input" type="number" placeholder="300000" value={newJob.salary_min}
                      onChange={e => setNewJob(p => ({ ...p, salary_min: e.target.value }))} />
                  </div>
                  <div>
                    <label className="input-label">Max Salary (₹)</label>
                    <input className="input" type="number" placeholder="600000" value={newJob.salary_max}
                      onChange={e => setNewJob(p => ({ ...p, salary_max: e.target.value }))} />
                  </div>
                </div>
                <div>
                  <label className="input-label">Application URL (optional)</label>
                  <input className="input" placeholder="https://..." value={newJob.application_url}
                    onChange={e => setNewJob(p => ({ ...p, application_url: e.target.value }))} />
                </div>
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.5rem', justifyContent: 'flex-end' }}>
                <button onClick={() => setShowCreateModal(false)} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleCreate} className="btn btn-primary btn-sm" disabled={creating || !newJob.title || !newJob.company || !newJob.description}>
                  {creating ? 'Posting...' : 'Post Job'}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
