'use client';

import { useState, useEffect } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { jobsAPI, resumesAPI } from '@/lib/api';

export default function JobDetailPage() {
  const router = useRouter();
  const params = useParams();
  const jobId = params.id as string;

  const [job, setJob] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [resumes, setResumes] = useState<any[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [coverLetter, setCoverLetter] = useState('');
  const [applying, setApplying] = useState(false);
  const [applied, setApplied] = useState(false);
  const [showApplyModal, setShowApplyModal] = useState(false);
  const [atsResult, setAtsResult] = useState<any>(null);
  const [analyzing, setAnalyzing] = useState(false);

  useEffect(() => {
    loadJob();
    loadResumes();
  }, [jobId]);

  const loadJob = async () => {
    setLoading(true);
    try {
      const { data } = await jobsAPI.get(jobId);
      setJob(data);
    } catch (err) {
      console.error('Failed to load job:', err);
    } finally {
      setLoading(false);
    }
  };

  const loadResumes = async () => {
    try {
      const { data } = await resumesAPI.list();
      setResumes(data.resumes || []);
      if (data.resumes?.length > 0) {
        const primary = data.resumes.find((r: any) => r.is_primary);
        setSelectedResumeId(primary?.id || data.resumes[0].id);
      }
    } catch { /* Not logged in or no resumes */ }
  };

  const handleApply = async () => {
    setApplying(true);
    try {
      await jobsAPI.apply(jobId, {
        resume_id: selectedResumeId || undefined,
        cover_letter: coverLetter || undefined,
      });
      setApplied(true);
      setShowApplyModal(false);
    } catch (err: any) {
      if (err.response?.status === 409) setApplied(true);
      console.error('Failed to apply:', err);
    } finally {
      setApplying(false);
    }
  };

  const handleAnalyze = async () => {
    if (!selectedResumeId) return;
    setAnalyzing(true);
    try {
      const { data } = await resumesAPI.analyze(selectedResumeId, jobId);
      setAtsResult(data);
    } catch (err) {
      console.error('ATS analysis failed:', err);
    } finally {
      setAnalyzing(false);
    }
  };

  const formatSalary = (min?: number, max?: number) => {
    if (!min && !max) return null;
    const fmt = (n: number) => n >= 100000 ? `₹${(n / 100000).toFixed(1)}L` : `₹${(n / 1000).toFixed(0)}K`;
    if (min && max) return `${fmt(min)} - ${fmt(max)}`;
    if (min) return `From ${fmt(min)}`;
    return `Up to ${fmt(max!)}`;
  };

  const getScoreColor = (score: number) => {
    if (score >= 0.8) return 'var(--color-accent-emerald)';
    if (score >= 0.6) return 'var(--color-accent-amber)';
    return 'var(--color-accent-red)';
  };

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', padding: '72px 1.5rem 2rem' }}>
        <div style={{ maxWidth: '800px', margin: '0 auto' }}>
          <div className="skeleton" style={{ width: '60%', height: '24px', marginBottom: '12px' }} />
          <div className="skeleton" style={{ width: '40%', height: '16px', marginBottom: '24px' }} />
          <div className="skeleton" style={{ width: '100%', height: '200px', borderRadius: 'var(--radius-md)' }} />
        </div>
      </div>
    );
  }

  if (!job) {
    return (
      <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
          <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🔍</div>
          <h3 style={{ fontWeight: '700', marginBottom: '0.5rem' }}>Job not found</h3>
          <Link href="/jobs" className="btn btn-primary btn-sm" style={{ marginTop: '1rem' }}>Back to Jobs</Link>
        </div>
      </div>
    );
  }

  const salary = formatSalary(job.salary_min, job.salary_max);

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Nav */}
      <nav style={{
        position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', height: '56px', maxWidth: '800px', margin: '0 auto', padding: '0 1.5rem' }}>
          <Link href="/jobs" style={{ fontSize: '1.25rem', textDecoration: 'none' }}>←</Link>
          <h1 style={{ fontSize: '1rem', fontWeight: '600', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{job.title}</h1>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '800px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Header */}
        <div className="glass-card" style={{ padding: '2rem', marginBottom: '1rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '1rem' }}>
            <div>
              <h1 style={{ fontSize: '1.5rem', fontWeight: '800', marginBottom: '0.5rem' }}>{job.title}</h1>
              <div style={{ fontSize: '1rem', color: 'var(--color-text-secondary)', marginBottom: '0.5rem' }}>
                {job.company}
                {job.location && <span> · 📍 {job.location}</span>}
                {job.is_remote && <span> · 🌐 Remote</span>}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '0.625rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
            <span className="badge badge-purple">{job.job_type.replace('_', ' ')}</span>
            <span className="badge badge-blue">{job.category}</span>
            {salary && <span className="badge badge-green">{salary}</span>}
            {job.campus && <span className="badge badge-amber">📍 {job.campus}</span>}
            {job.experience_min_years > 0 && <span className="badge badge-blue">{job.experience_min_years}+ yrs exp</span>}
          </div>

          <div style={{ display: 'flex', gap: '1.5rem', fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>
            <span>👁 {job.views_count} views</span>
            <span>📝 {job.applications_count} applied</span>
            <span>Posted {new Date(job.created_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}</span>
          </div>

          {/* Apply / Analyze Buttons */}
          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem' }}>
            {applied ? (
              <button className="btn btn-secondary btn-sm" disabled>✅ Applied</button>
            ) : (
              <button onClick={() => setShowApplyModal(true)} className="btn btn-primary">Apply Now</button>
            )}
            {resumes.length > 0 && (
              <button onClick={handleAnalyze} className="btn btn-secondary" disabled={analyzing}>
                {analyzing ? '⏳ Analyzing...' : '📊 Check ATS Score'}
              </button>
            )}
            {job.application_url && (
              <a href={job.application_url} target="_blank" rel="noopener noreferrer" className="btn btn-secondary">
                External Link ↗
              </a>
            )}
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: atsResult ? '1fr 320px' : '1fr', gap: '1rem' }}>
          {/* Description */}
          <div className="glass-card" style={{ padding: '1.5rem' }}>
            <h2 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '1rem' }}>Job Description</h2>
            <div style={{ fontSize: '0.9375rem', lineHeight: '1.7', color: 'var(--color-text-secondary)', whiteSpace: 'pre-wrap' }}>
              {job.description}
            </div>

            {/* Skills */}
            {(job.required_skills?.length > 0 || job.preferred_skills?.length > 0) && (
              <div style={{ marginTop: '1.5rem' }}>
                {job.required_skills?.length > 0 && (
                  <>
                    <h3 style={{ fontSize: '0.9375rem', fontWeight: '700', marginBottom: '0.5rem' }}>Required Skills</h3>
                    <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
                      {job.required_skills.map((s: string) => (
                        <span key={s} style={{
                          fontSize: '0.75rem', padding: '4px 10px', borderRadius: '6px',
                          background: atsResult?.matching_skills?.includes(s) ? 'rgba(16,185,129,0.12)' : 'rgba(139,92,246,0.08)',
                          color: atsResult?.matching_skills?.includes(s) ? 'var(--color-accent-emerald)' : 'var(--color-accent-purple)',
                          border: `1px solid ${atsResult?.matching_skills?.includes(s) ? 'rgba(16,185,129,0.2)' : 'rgba(139,92,246,0.15)'}`,
                        }}>{atsResult?.matching_skills?.includes(s) ? '✓ ' : ''}{s}</span>
                      ))}
                    </div>
                  </>
                )}
                {job.preferred_skills?.length > 0 && (
                  <>
                    <h3 style={{ fontSize: '0.9375rem', fontWeight: '700', marginBottom: '0.5rem' }}>Preferred Skills</h3>
                    <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap' }}>
                      {job.preferred_skills.map((s: string) => (
                        <span key={s} style={{
                          fontSize: '0.75rem', padding: '4px 10px', borderRadius: '6px',
                          background: 'rgba(59,130,246,0.06)', color: 'var(--color-accent-blue)',
                          border: '1px solid rgba(59,130,246,0.12)',
                        }}>{s}</span>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}
          </div>

          {/* ATS Score Panel */}
          {atsResult && (
            <div className="glass-card animate-fade-in" style={{ padding: '1.25rem', alignSelf: 'flex-start' }}>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '1rem' }}>📊 ATS Analysis</h3>

              {/* Score Circle */}
              <div style={{ textAlign: 'center', marginBottom: '1.25rem' }}>
                <div style={{
                  width: '80px', height: '80px', borderRadius: '50%', margin: '0 auto',
                  background: `conic-gradient(${getScoreColor(atsResult.ats_score)} ${atsResult.ats_score * 360}deg, rgba(255,255,255,0.05) 0deg)`,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                  <div style={{
                    width: '64px', height: '64px', borderRadius: '50%',
                    background: 'var(--color-bg-primary)', display: 'flex',
                    alignItems: 'center', justifyContent: 'center',
                  }}>
                    <span style={{ fontSize: '1.25rem', fontWeight: '800', color: getScoreColor(atsResult.ats_score) }}>
                      {Math.round(atsResult.ats_score * 100)}%
                    </span>
                  </div>
                </div>
              </div>

              {/* Section Scores */}
              {atsResult.section_scores && Object.entries(atsResult.section_scores).map(([key, val]) => (
                <div key={key} style={{ marginBottom: '0.625rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', marginBottom: '3px' }}>
                    <span style={{ color: 'var(--color-text-secondary)', textTransform: 'capitalize' }}>{key.replace('_', ' ')}</span>
                    <span style={{ fontWeight: '600', color: getScoreColor(val as number) }}>{Math.round((val as number) * 100)}%</span>
                  </div>
                  <div style={{ width: '100%', height: '4px', borderRadius: '2px', background: 'var(--color-bg-secondary)' }}>
                    <div style={{
                      width: `${(val as number) * 100}%`, height: '100%', borderRadius: '2px',
                      background: getScoreColor(val as number), transition: 'width 0.5s ease-out',
                    }} />
                  </div>
                </div>
              ))}

              {/* Matching Skills */}
              {atsResult.matching_skills?.length > 0 && (
                <div style={{ marginTop: '1rem' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', marginBottom: '4px' }}>Matching</div>
                  <div style={{ display: 'flex', gap: '3px', flexWrap: 'wrap' }}>
                    {atsResult.matching_skills.map((s: string) => (
                      <span key={s} style={{ fontSize: '0.625rem', padding: '2px 6px', borderRadius: '3px', background: 'rgba(16,185,129,0.1)', color: 'var(--color-accent-emerald)' }}>✓ {s}</span>
                    ))}
                  </div>
                </div>
              )}

              {/* Missing Skills */}
              {atsResult.missing_skills?.length > 0 && (
                <div style={{ marginTop: '0.75rem' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', marginBottom: '4px' }}>Missing</div>
                  <div style={{ display: 'flex', gap: '3px', flexWrap: 'wrap' }}>
                    {atsResult.missing_skills.map((s: string) => (
                      <span key={s} style={{ fontSize: '0.625rem', padding: '2px 6px', borderRadius: '3px', background: 'rgba(239,68,68,0.08)', color: 'var(--color-accent-red)' }}>✕ {s}</span>
                    ))}
                  </div>
                </div>
              )}

              {/* Recommendations */}
              {atsResult.recommendations?.length > 0 && (
                <div style={{ marginTop: '1rem', paddingTop: '0.75rem', borderTop: '1px solid var(--glass-border)' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', marginBottom: '6px' }}>Tips</div>
                  {atsResult.recommendations.map((r: string, i: number) => (
                    <div key={i} style={{ fontSize: '0.75rem', color: 'var(--color-text-secondary)', marginBottom: '4px', lineHeight: '1.4' }}>
                      💡 {r}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Apply Modal */}
        {showApplyModal && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem',
          }} onClick={e => { if (e.target === e.currentTarget) setShowApplyModal(false); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '460px', padding: '2rem' }}>
              <h3 style={{ fontSize: '1.25rem', fontWeight: '700', marginBottom: '0.25rem' }}>Apply to {job.title}</h3>
              <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)', marginBottom: '1.25rem' }}>{job.company}</p>

              {resumes.length > 0 && (
                <div style={{ marginBottom: '1rem' }}>
                  <label className="input-label">Select Resume</label>
                  <select className="input" value={selectedResumeId} onChange={e => setSelectedResumeId(e.target.value)}>
                    {resumes.map((r: any) => (
                      <option key={r.id} value={r.id}>{r.title}{r.is_primary ? ' (Primary)' : ''}</option>
                    ))}
                  </select>
                </div>
              )}

              <div style={{ marginBottom: '1rem' }}>
                <label className="input-label">Cover Letter (optional)</label>
                <textarea className="textarea" rows={4} placeholder="Tell the employer why you're a great fit..."
                  value={coverLetter} onChange={e => setCoverLetter(e.target.value)} />
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                <button onClick={() => setShowApplyModal(false)} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleApply} className="btn btn-primary btn-sm" disabled={applying}>
                  {applying ? 'Submitting...' : 'Submit Application'}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
