'use client';

import { useState, useEffect, useRef } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import api, { resumesAPI } from '@/lib/api';

interface Resume {
  id: string;
  title: string;
  file_url: string;
  file_type: string;
  extracted_skills: string[];
  extracted_education: any[];
  extracted_experience: any[];
  is_primary: boolean;
  created_at: string;
}

interface AuditResult {
  readiness_score: number;
  jd_ats_score?: number | null;
  matching_skills: string[];
  missing_skills: string[];
  strengths: string[];
  suggestions: string[];
  improved_summary: string;
  skills: string[];
  saved_resume?: Resume | null;
}

export default function ResumePage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadTitle, setUploadTitle] = useState('');
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedResume, setSelectedResume] = useState<Resume | null>(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // ATS Audit & Resume Builder State
  const [targetRole, setTargetRole] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [buildTitle, setBuildTitle] = useState('CampusEra ATS Resume');
  const [building, setBuilding] = useState(false);
  const [auditResult, setAuditResult] = useState<AuditResult | null>(null);

  useEffect(() => {
    if (!localStorage.getItem('ht_user')) {
      router.push('/login');
      return;
    }
    loadResumes();
  }, [router]);

  const loadResumes = async () => {
    setLoading(true);
    try {
      const { data } = await resumesAPI.list();
      const list: Resume[] = data.resumes || [];
      setResumes(list);
      if (list.length > 0 && !selectedResume) {
        setSelectedResume(list.find(r => r.is_primary) || list[0]);
      }
    } catch (err: any) {
      if (err.response?.status === 401) {
        router.push('/login');
        return;
      }
      setError('Could not load resumes. Please sign in again.');
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setError('');
    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      formData.append('title', uploadTitle.trim() || selectedFile.name.replace(/\.(pdf|docx)$/i, ''));
      formData.append('is_primary', resumes.length === 0 ? 'true' : 'false');
      const { data } = await resumesAPI.upload(formData);
      setShowUploadModal(false);
      setSelectedFile(null);
      setUploadTitle('');
      setSelectedResume(data);
      setSuccess('Resume uploaded & parsed! Extracted skills and experience are ready.');
      await loadResumes();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Resume upload failed. Ensure PDF/DOCX under 10MB.');
    } finally {
      setUploading(false);
    }
  };

  const handleSetPrimary = async (id: string) => {
    setError('');
    try {
      const { data } = await resumesAPI.setPrimary(id);
      setSelectedResume(data);
      setSuccess(`"${data.title}" set as Primary Resume for the AI Job Form Agent.`);
      await loadResumes();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update primary resume.');
    }
  };

  const handleAuditOrBuild = async (savePdf: boolean) => {
    setBuilding(true);
    setError('');
    setSuccess('');
    try {
      const { data } = await resumesAPI.buildImprove({
        resume_id: selectedResume?.id,
        target_role: targetRole.trim(),
        job_description: jobDescription.trim(),
        title: buildTitle.trim() || 'CampusEra ATS Resume',
        save_as_pdf: savePdf,
        set_primary: true,
      });
      setAuditResult(data);
      if (savePdf && data.saved_resume) {
        setSuccess(`Generated "${data.saved_resume.title}" PDF from your Job Profile & set as Primary Resume!`);
        setSelectedResume(data.saved_resume);
        await loadResumes();
      } else {
        setSuccess('ATS audit & improvement suggestions generated!');
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'ATS Audit / Resume Builder failed.');
    } finally {
      setBuilding(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this resume?')) return;
    try {
      await resumesAPI.delete(id);
      if (selectedResume?.id === id) setSelectedResume(null);
      loadResumes();
    } catch {
      setError('Failed to delete resume.');
    }
  };

  const handleDownload = async (resume: Resume) => {
    try {
      const url = resume.file_url;
      if (url.startsWith('/api/v1/')) {
        const rel = url.slice('/api/v1'.length);
        const resp = await api.get(rel, { responseType: 'blob' });
        const blobUrl = URL.createObjectURL(resp.data);
        window.open(blobUrl, '_blank', 'noopener,noreferrer');
      } else {
        window.open(url, '_blank', 'noopener,noreferrer');
      }
    } catch {
      setError('Could not download resume file.');
    }
  };

  const formatDate = (dateStr: string) =>
    new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }}>
      {/* Clean CampusEra Nav */}
      <nav className="ce-navbar">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: '60px', maxWidth: '1020px', margin: '0 auto', padding: '0 1.25rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <Link href="/agent" className="btn btn-ghost btn-sm">← Job Agent</Link>
            <h1 style={{ fontSize: '1.1rem', fontWeight: '800' }}>📄 Resume Parser &amp; ATS Builder</h1>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <Link href="/agent?tab=profile" className="btn btn-secondary btn-sm">📝 Job Profile</Link>
            <button onClick={() => setShowUploadModal(true)} className="btn btn-primary btn-sm">+ Upload PDF/DOCX</button>
          </div>
        </div>
      </nav>

      <main style={{ maxWidth: '1020px', margin: '0 auto', padding: '80px 1.25rem 3rem' }}>
        {error && (
          <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: 'rgba(220,38,38,0.08)', border: '1px solid rgba(220,38,38,0.25)', color: 'var(--color-accent-red)', marginBottom: '1rem', fontSize: '0.85rem' }}>
            {error}
          </div>
        )}
        {success && (
          <div style={{ padding: '0.75rem 1rem', borderRadius: 'var(--radius-md)', background: '#ECFDF5', border: '1px solid #A7F3D0', color: '#047857', marginBottom: '1rem', fontSize: '0.85rem' }}>
            ✅ {success}
          </div>
        )}

        {/* AI Resume Audit & Builder Card */}
        <div className="glass-card" style={{ padding: '1.5rem', marginBottom: '1.5rem', background: 'var(--color-bg-card)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
            <div>
              <h2 style={{ fontSize: '1.15rem', fontWeight: '800', marginBottom: '0.25rem' }}>
                ✨ AI Resume Improver &amp; Job-Profile PDF Builder
              </h2>
              <p style={{ fontSize: '0.82rem', color: 'var(--color-text-secondary)' }}>
                Audit your parsed resume against any target role or Job Description, or generate a clean ATS-ready PDF from your Job Profile so the agent applies with your best resume.
              </p>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.75rem', marginBottom: '0.75rem' }}>
            <div>
              <label className="input-label">Target Role</label>
              <input className="input" placeholder="e.g. Software Engineer Intern" value={targetRole} onChange={e => setTargetRole(e.target.value)} />
            </div>
            <div>
              <label className="input-label">Built PDF Title</label>
              <input className="input" placeholder="CampusEra ATS Resume" value={buildTitle} onChange={e => setBuildTitle(e.target.value)} />
            </div>
          </div>

          <div style={{ marginBottom: '0.9rem' }}>
            <label className="input-label">Paste Job Description (Optional — for keyword ATS match)</label>
            <textarea
              className="input"
              rows={3}
              placeholder="Paste skills / requirements from a job post to check missing keywords..."
              value={jobDescription}
              onChange={e => setJobDescription(e.target.value)}
            />
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
            <button onClick={() => handleAuditOrBuild(false)} disabled={building} className="btn btn-secondary btn-sm">
              {building ? '⏳ Analyzing...' : '🔍 Audit & Get Improvement Tips'}
            </button>
            <button onClick={() => handleAuditOrBuild(true)} disabled={building} className="btn btn-primary btn-sm">
              {building ? '⏳ Building PDF...' : '📄 Build & Save ATS PDF Resume (Set Primary)'}
            </button>
          </div>

          {auditResult && (
            <div style={{ marginTop: '1.25rem', padding: '1rem', borderRadius: 'var(--radius-md)', background: 'var(--color-surface-subtle)', border: '1px solid var(--glass-border)' }}>
              <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
                <div>
                  <span style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Profile &amp; Resume Readiness</span>
                  <div style={{ fontSize: '1.5rem', fontWeight: '800', color: auditResult.readiness_score >= 75 ? '#15803D' : '#D97706' }}>
                    {auditResult.readiness_score}/100
                  </div>
                </div>
                {auditResult.jd_ats_score != null && (
                  <div>
                    <span style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', textTransform: 'uppercase' }}>Job Description ATS Match</span>
                    <div style={{ fontSize: '1.5rem', fontWeight: '800', color: '#0284C7' }}>
                      {auditResult.jd_ats_score}%
                    </div>
                  </div>
                )}
              </div>

              {auditResult.strengths.length > 0 && (
                <div style={{ marginBottom: '0.6rem', fontSize: '0.82rem', color: '#15803D' }}>
                  <strong>Strengths:</strong> {auditResult.strengths.join(' · ')}
                </div>
              )}

              {auditResult.missing_skills.length > 0 && (
                <div style={{ marginBottom: '0.6rem', fontSize: '0.82rem', color: '#B45309' }}>
                  <strong>Missing JD Keywords:</strong> {auditResult.missing_skills.join(', ')}
                </div>
              )}

              {auditResult.suggestions.length > 0 && (
                <ul style={{ margin: '0.5rem 0 0 1.2rem', fontSize: '0.82rem', color: 'var(--color-text-secondary)', lineHeight: '1.6' }}>
                  {auditResult.suggestions.map((s, idx) => <li key={idx}>{s}</li>)}
                </ul>
              )}
            </div>
          )}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: selectedResume ? '1fr 1fr' : '1fr', gap: '1rem' }}>
          {/* Resume List */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            {loading ? (
              [1, 2].map(i => (
                <div key={i} className="glass-card" style={{ padding: '1.25rem' }}>
                  <div className="skeleton" style={{ width: '60%', height: '14px', marginBottom: '8px' }} />
                  <div className="skeleton" style={{ width: '40%', height: '12px' }} />
                </div>
              ))
            ) : resumes.length === 0 ? (
              <div className="glass-card" style={{ padding: '2.5rem', textAlign: 'center' }}>
                <div style={{ fontSize: '2.5rem', marginBottom: '0.75rem' }}>📄</div>
                <h3 style={{ fontSize: '1.1rem', fontWeight: '700', marginBottom: '0.4rem' }}>No resumes uploaded yet</h3>
                <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.85rem', marginBottom: '1rem' }}>
                  Upload a PDF/DOCX or click &quot;Build &amp; Save ATS PDF Resume&quot; above using your Job Profile.
                </p>
                <button onClick={() => setShowUploadModal(true)} className="btn btn-primary btn-sm">+ Upload Resume</button>
              </div>
            ) : (
              resumes.map((resume) => (
                <div
                  key={resume.id}
                  className="glass-card"
                  style={{
                    padding: '1.2rem', cursor: 'pointer',
                    borderColor: selectedResume?.id === resume.id ? 'var(--color-accent-primary)' : 'var(--glass-border)',
                  }}
                  onClick={() => setSelectedResume(resume)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                    <div style={{ display: 'flex', gap: '0.625rem', alignItems: 'center' }}>
                      <div style={{
                        width: '36px', height: '36px', borderRadius: 'var(--radius-sm)',
                        background: resume.file_type === 'pdf' ? '#FFE1EA' : '#E0F2FE',
                        display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.95rem',
                      }}>
                        {resume.file_type === 'pdf' ? '📕' : '📘'}
                      </div>
                      <div>
                        <div style={{ fontWeight: '700', fontSize: '0.95rem' }}>{resume.title}</div>
                        <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                          {resume.file_type.toUpperCase()} · {formatDate(resume.created_at)}
                        </div>
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: '0.375rem', alignItems: 'center' }}>
                      {resume.is_primary ? (
                        <span className="badge badge-green" style={{ fontSize: '0.65rem' }}>✓ Primary Agent Resume</span>
                      ) : (
                        <button
                          type="button"
                          onClick={e => { e.stopPropagation(); handleSetPrimary(resume.id); }}
                          className="btn btn-secondary btn-sm"
                          style={{ fontSize: '0.7rem', padding: '0.2rem 0.55rem' }}
                        >
                          Set Primary
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={e => { e.stopPropagation(); handleDelete(resume.id); }}
                        className="btn btn-ghost btn-icon"
                        style={{ fontSize: '0.85rem', width: '28px', height: '28px' }}
                      >🗑</button>
                    </div>
                  </div>

                  {resume.extracted_skills.length > 0 && (
                    <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap', marginTop: '0.5rem' }}>
                      {resume.extracted_skills.slice(0, 8).map(skill => (
                        <span key={skill} style={{
                          fontSize: '0.68rem', padding: '2px 7px', borderRadius: '4px',
                          background: '#FFE1EA', color: '#E51F52', fontWeight: '600',
                        }}>{skill}</span>
                      ))}
                      {resume.extracted_skills.length > 8 && (
                        <span style={{ fontSize: '0.68rem', color: 'var(--color-text-muted)', alignSelf: 'center' }}>
                          +{resume.extracted_skills.length - 8}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          {/* Resume Detail Panel */}
          {selectedResume && (
            <div className="glass-card animate-fade-in" style={{ padding: '1.5rem', alignSelf: 'flex-start' }}>
              <h3 style={{ fontSize: '1.125rem', fontWeight: '800', marginBottom: '0.25rem' }}>{selectedResume.title}</h3>
              <p style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginBottom: '1.1rem' }}>
                Uploaded {formatDate(selectedResume.created_at)}
              </p>

              {selectedResume.extracted_skills.length > 0 && (
                <div style={{ marginBottom: '1.1rem' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.45rem' }}>
                    Extracted Skills ({selectedResume.extracted_skills.length})
                  </div>
                  <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                    {selectedResume.extracted_skills.map(skill => (
                      <span key={skill} style={{
                        fontSize: '0.74rem', padding: '4px 9px', borderRadius: '6px',
                        background: '#FFF1D2', color: '#B45309', fontWeight: '600',
                      }}>{skill}</span>
                    ))}
                  </div>
                </div>
              )}

              {selectedResume.extracted_education.length > 0 && (
                <div style={{ marginBottom: '1.1rem' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.45rem' }}>
                    Education ({selectedResume.extracted_education.length})
                  </div>
                  {selectedResume.extracted_education.map((edu, i) => (
                    <div key={i} style={{
                      padding: '0.5rem 0.75rem', borderRadius: 'var(--radius-sm)',
                      background: 'var(--color-surface-subtle)', marginBottom: '0.375rem',
                      fontSize: '0.8rem', color: 'var(--color-text-secondary)',
                    }}>
                      {edu.degree && <span className="badge badge-blue" style={{ fontSize: '0.6rem', marginRight: '0.375rem' }}>{edu.degree}</span>}
                      {edu.text}
                    </div>
                  ))}
                </div>
              )}

              {selectedResume.extracted_experience.length > 0 && (
                <div style={{ marginBottom: '1.1rem' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.45rem' }}>
                    Experience ({selectedResume.extracted_experience.length})
                  </div>
                  {selectedResume.extracted_experience.slice(0, 5).map((exp, i) => (
                    <div key={i} style={{
                      padding: '0.5rem 0.75rem', borderRadius: 'var(--radius-sm)',
                      background: 'var(--color-surface-subtle)', marginBottom: '0.375rem',
                      fontSize: '0.8rem', color: 'var(--color-text-secondary)',
                    }}>
                      {exp.text}
                    </div>
                  ))}
                </div>
              )}

              <div style={{ display: 'flex', gap: '0.5rem', paddingTop: '0.75rem', borderTop: '1px solid var(--glass-border)', flexWrap: 'wrap' }}>
                <Link href="/agent?tab=profile" className="btn btn-primary btn-sm" style={{ flex: 1, textAlign: 'center' }}>
                  Sync to Job Profile →
                </Link>
                <button type="button" onClick={() => handleDownload(selectedResume)} className="btn btn-secondary btn-sm">
                  Download PDF
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Upload Modal */}
        {showUploadModal && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(20,20,20,0.45)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem',
          }} onClick={e => { if (e.target === e.currentTarget) setShowUploadModal(false); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '440px', padding: '2rem', background: 'var(--color-bg-card)' }}>
              <h3 style={{ fontSize: '1.25rem', fontWeight: '800', marginBottom: '1rem' }}>Upload Resume</h3>

              <div
                style={{
                  border: '2px dashed var(--color-accent-primary)', borderRadius: 'var(--radius-md)',
                  padding: '1.75rem', textAlign: 'center', cursor: 'pointer', marginBottom: '1rem',
                  background: selectedFile ? 'rgba(34, 197, 94, 0.12)' : 'var(--color-surface-subtle)',
                }}
                onClick={() => fileInputRef.current?.click()}
              >
                {selectedFile ? (
                  <>
                    <div style={{ fontSize: '2rem', marginBottom: '0.4rem' }}>{selectedFile.name.endsWith('.pdf') ? '📕' : '📘'}</div>
                    <div style={{ fontWeight: '700', fontSize: '0.9rem' }}>{selectedFile.name}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>{(selectedFile.size / 1024).toFixed(0)} KB</div>
                  </>
                ) : (
                  <>
                    <div style={{ fontSize: '2.25rem', marginBottom: '0.5rem' }}>📤</div>
                    <div style={{ fontWeight: '700', marginBottom: '0.2rem' }}>Select your PDF or DOCX resume</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>Max 10MB</div>
                  </>
                )}
              </div>
              <input ref={fileInputRef} type="file" accept=".pdf,.docx" style={{ display: 'none' }}
                onChange={e => { if (e.target.files?.[0]) setSelectedFile(e.target.files[0]); }} />

              <div style={{ marginBottom: '1rem' }}>
                <label className="input-label">Resume Title</label>
                <input className="input" placeholder="e.g. Software Engineer Resume" value={uploadTitle} onChange={e => setUploadTitle(e.target.value)} />
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                <button onClick={() => { setShowUploadModal(false); setSelectedFile(null); }} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleUpload} className="btn btn-primary btn-sm" disabled={!selectedFile || uploading}>
                  {uploading ? '⏳ Uploading & Parsing...' : 'Upload & Parse'}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
