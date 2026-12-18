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

  useEffect(() => {
    loadResumes();
  }, []);

  const loadResumes = async () => {
    setLoading(true);
    try {
      const { data } = await resumesAPI.list();
      setResumes(data.resumes || []);
    } catch (err) {
      console.error('Failed to load resumes:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append('file', selectedFile);
      formData.append('title', uploadTitle || selectedFile.name);
      formData.append('is_primary', resumes.length === 0 ? 'true' : 'false');
      await resumesAPI.upload(formData);
      setShowUploadModal(false);
      setSelectedFile(null);
      setUploadTitle('');
      loadResumes();
    } catch (err) {
      console.error('Upload failed:', err);
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this resume?')) return;
    try {
      await resumesAPI.delete(id);
      if (selectedResume?.id === id) setSelectedResume(null);
      loadResumes();
    } catch (err) {
      console.error('Delete failed:', err);
    }
  };

  const formatDate = (dateStr: string) =>
    new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });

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
            <span style={{ fontSize: '1.25rem' }}>📄</span>
            <h1 style={{ fontSize: '1.125rem', fontWeight: '700' }}>Resume Manager</h1>
          </div>
          <button onClick={() => setShowUploadModal(true)} className="btn btn-primary btn-sm">+ Upload Resume</button>
        </div>
      </nav>

      <main style={{ paddingTop: '72px', maxWidth: '960px', margin: '0 auto', padding: '72px 1.5rem 2rem' }}>
        {/* Info Banner */}
        <div className="glass-card" style={{
          padding: '1rem 1.25rem', marginBottom: '1.25rem',
          background: 'linear-gradient(135deg, rgba(139,92,246,0.06), rgba(16,185,129,0.06))',
          borderColor: 'rgba(139,92,246,0.15)',
        }}>
          <div style={{ display: 'flex', gap: '0.625rem', alignItems: 'center' }}>
            <span style={{ fontSize: '1.25rem' }}>🤖</span>
            <div>
              <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>AI-Powered Resume Analysis</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--color-text-secondary)' }}>
                Upload your resume to extract skills, check ATS scores, and get improvement tips
              </div>
            </div>
          </div>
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
              <div className="glass-card" style={{ padding: '3rem', textAlign: 'center' }}>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📄</div>
                <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.5rem' }}>No resumes yet</h3>
                <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem', marginBottom: '1rem' }}>
                  Upload your first resume to get started with AI analysis
                </p>
                <button onClick={() => setShowUploadModal(true)} className="btn btn-primary btn-sm">Upload Resume</button>
              </div>
            ) : (
              resumes.map((resume, i) => (
                <div
                  key={resume.id}
                  className="glass-card"
                  style={{
                    padding: '1.25rem', cursor: 'pointer',
                    borderColor: selectedResume?.id === resume.id ? 'rgba(139,92,246,0.4)' : 'var(--glass-border)',
                    animation: `fadeIn 0.3s ease-out ${i * 0.05}s both`,
                  }}
                  onClick={() => setSelectedResume(resume)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                    <div style={{ display: 'flex', gap: '0.625rem', alignItems: 'center' }}>
                      <div style={{
                        width: '36px', height: '36px', borderRadius: 'var(--radius-sm)',
                        background: resume.file_type === 'pdf' ? 'rgba(239,68,68,0.1)' : 'rgba(59,130,246,0.1)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.875rem',
                      }}>
                        {resume.file_type === 'pdf' ? '📕' : '📘'}
                      </div>
                      <div>
                        <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>{resume.title}</div>
                        <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                          {resume.file_type.toUpperCase()} · {formatDate(resume.created_at)}
                        </div>
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: '0.375rem', alignItems: 'center' }}>
                      {resume.is_primary && <span className="badge badge-green" style={{ fontSize: '0.625rem' }}>Primary</span>}
                      <button
                        onClick={e => { e.stopPropagation(); handleDelete(resume.id); }}
                        className="btn btn-ghost btn-icon"
                        style={{ fontSize: '0.875rem', width: '28px', height: '28px' }}
                      >🗑</button>
                    </div>
                  </div>

                  {/* Extracted Skills Preview */}
                  {resume.extracted_skills.length > 0 && (
                    <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap', marginTop: '0.5rem' }}>
                      {resume.extracted_skills.slice(0, 8).map(skill => (
                        <span key={skill} style={{
                          fontSize: '0.625rem', padding: '2px 6px', borderRadius: '3px',
                          background: 'rgba(139,92,246,0.08)', color: 'var(--color-accent-purple)',
                        }}>{skill}</span>
                      ))}
                      {resume.extracted_skills.length > 8 && (
                        <span style={{ fontSize: '0.625rem', color: 'var(--color-text-muted)', alignSelf: 'center' }}>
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
              <h3 style={{ fontSize: '1.125rem', fontWeight: '700', marginBottom: '0.25rem' }}>{selectedResume.title}</h3>
              <p style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginBottom: '1.25rem' }}>
                Uploaded {formatDate(selectedResume.created_at)}
              </p>

              {/* Skills */}
              {selectedResume.extracted_skills.length > 0 && (
                <div style={{ marginBottom: '1.25rem' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.5rem' }}>
                    Extracted Skills ({selectedResume.extracted_skills.length})
                  </div>
                  <div style={{ display: 'flex', gap: '0.375rem', flexWrap: 'wrap' }}>
                    {selectedResume.extracted_skills.map(skill => (
                      <span key={skill} style={{
                        fontSize: '0.75rem', padding: '4px 10px', borderRadius: '6px',
                        background: 'rgba(139,92,246,0.08)', color: 'var(--color-accent-purple)',
                        border: '1px solid rgba(139,92,246,0.15)',
                      }}>{skill}</span>
                    ))}
                  </div>
                </div>
              )}

              {/* Education */}
              {selectedResume.extracted_education.length > 0 && (
                <div style={{ marginBottom: '1.25rem' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.5rem' }}>
                    Education ({selectedResume.extracted_education.length})
                  </div>
                  {selectedResume.extracted_education.map((edu, i) => (
                    <div key={i} style={{
                      padding: '0.5rem 0.75rem', borderRadius: 'var(--radius-sm)',
                      background: 'rgba(0,0,0,0.15)', marginBottom: '0.375rem',
                      fontSize: '0.8125rem', color: 'var(--color-text-secondary)',
                    }}>
                      {edu.degree && <span className="badge badge-blue" style={{ fontSize: '0.5625rem', marginRight: '0.375rem' }}>{edu.degree}</span>}
                      {edu.text}
                    </div>
                  ))}
                </div>
              )}

              {/* Experience */}
              {selectedResume.extracted_experience.length > 0 && (
                <div style={{ marginBottom: '1.25rem' }}>
                  <div style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '0.5rem' }}>
                    Experience ({selectedResume.extracted_experience.length})
                  </div>
                  {selectedResume.extracted_experience.slice(0, 5).map((exp, i) => (
                    <div key={i} style={{
                      padding: '0.5rem 0.75rem', borderRadius: 'var(--radius-sm)',
                      background: 'rgba(0,0,0,0.15)', marginBottom: '0.375rem',
                      fontSize: '0.8125rem', color: 'var(--color-text-secondary)',
                    }}>
                      {exp.text}
                    </div>
                  ))}
                </div>
              )}

              {/* Actions */}
              <div style={{ display: 'flex', gap: '0.5rem', paddingTop: '0.75rem', borderTop: '1px solid var(--glass-border)' }}>
                <Link href="/jobs" className="btn btn-primary btn-sm" style={{ flex: 1, textAlign: 'center' }}>
                  Browse Jobs &amp; Check ATS
                </Link>
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const url = selectedResume.file_url;
                      if (url.startsWith('/api/v1/')) {
                        const rel = url.slice('/api/v1'.length);
                        const resp = await api.get(rel, { responseType: 'blob' });
                        const blobUrl = URL.createObjectURL(resp.data);
                        window.open(blobUrl, '_blank', 'noopener,noreferrer');
                      } else {
                        window.open(url, '_blank', 'noopener,noreferrer');
                      }
                    } catch (err) {
                      console.error('Download failed:', err);
                    }
                  }}
                  className="btn btn-secondary btn-sm"
                >
                  Download
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Upload Modal */}
        {showUploadModal && (
          <div style={{
            position: 'fixed', inset: 0, zIndex: 100,
            background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem',
          }} onClick={e => { if (e.target === e.currentTarget) setShowUploadModal(false); }}>
            <div className="glass-card animate-fade-in" style={{ width: '100%', maxWidth: '440px', padding: '2rem' }}>
              <h3 style={{ fontSize: '1.25rem', fontWeight: '700', marginBottom: '1.25rem' }}>Upload Resume</h3>

              <div
                style={{
                  border: '2px dashed rgba(139,92,246,0.3)', borderRadius: 'var(--radius-md)',
                  padding: '2rem', textAlign: 'center', cursor: 'pointer', marginBottom: '1rem',
                  background: selectedFile ? 'rgba(16,185,129,0.05)' : 'transparent',
                  transition: 'all 0.2s ease',
                }}
                onClick={() => fileInputRef.current?.click()}
                onDragOver={e => { e.preventDefault(); e.currentTarget.style.borderColor = 'rgba(139,92,246,0.6)'; }}
                onDragLeave={e => { e.currentTarget.style.borderColor = 'rgba(139,92,246,0.3)'; }}
                onDrop={e => {
                  e.preventDefault();
                  e.currentTarget.style.borderColor = 'rgba(139,92,246,0.3)';
                  const file = e.dataTransfer.files[0];
                  if (file) setSelectedFile(file);
                }}
              >
                {selectedFile ? (
                  <>
                    <div style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>
                      {selectedFile.name.endsWith('.pdf') ? '📕' : '📘'}
                    </div>
                    <div style={{ fontWeight: '600', fontSize: '0.9375rem' }}>{selectedFile.name}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                      {(selectedFile.size / 1024).toFixed(0)} KB
                    </div>
                  </>
                ) : (
                  <>
                    <div style={{ fontSize: '2.5rem', marginBottom: '0.75rem' }}>📤</div>
                    <div style={{ fontWeight: '600', marginBottom: '0.25rem' }}>Drop your resume here</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>PDF or DOCX, max 10MB</div>
                  </>
                )}
              </div>
              <input ref={fileInputRef} type="file" accept=".pdf,.docx" style={{ display: 'none' }}
                onChange={e => { if (e.target.files?.[0]) setSelectedFile(e.target.files[0]); }} />

              <div style={{ marginBottom: '1rem' }}>
                <label className="input-label">Resume Title</label>
                <input className="input" placeholder="e.g. Software Engineer Resume"
                  value={uploadTitle} onChange={e => setUploadTitle(e.target.value)} />
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                <button onClick={() => { setShowUploadModal(false); setSelectedFile(null); }} className="btn btn-secondary btn-sm">Cancel</button>
                <button onClick={handleUpload} className="btn btn-primary btn-sm" disabled={!selectedFile || uploading}>
                  {uploading ? '⏳ Uploading & Parsing...' : 'Upload & Analyze'}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
