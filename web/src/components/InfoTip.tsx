'use client';

import { useState, useRef, useEffect } from 'react';

export default function InfoTip({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  return (
    <span ref={wrapRef} style={{ position: 'relative', display: 'inline-flex', alignItems: 'center' }} onClick={e => e.stopPropagation()}>
      <button
        type="button"
        aria-label="More info"
        onClick={() => setOpen(v => !v)}
        style={{
          width: '18px',
          height: '18px',
          borderRadius: '9999px',
          border: '1px solid var(--color-border)',
          background: 'var(--color-surface-subtle)',
          color: 'var(--color-text-muted)',
          fontSize: '11px',
          fontWeight: '700',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          cursor: 'pointer',
          lineHeight: 1,
        }}
      >
        i
      </button>
      {open && (
        <div
          style={{
            position: 'absolute',
            top: '24px',
            left: 0,
            zIndex: 60,
            width: '235px',
            padding: '0.6rem 0.75rem',
            borderRadius: '12px',
            background: 'var(--color-bg-card)',
            border: '1px solid var(--color-border)',
            boxShadow: 'var(--shadow-lg)',
            color: 'var(--color-text-secondary)',
            fontSize: '0.75rem',
            fontWeight: '400',
            lineHeight: 1.45,
            textAlign: 'left',
          }}
        >
          {text}
        </div>
      )}
    </span>
  );
}
