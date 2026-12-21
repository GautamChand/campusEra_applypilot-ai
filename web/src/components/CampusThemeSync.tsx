'use client';

import { useEffect } from 'react';

const CAMPUSE_CYCLE = [
  { primary: '#FF2A85', dark: '#E51F52', secondary: '#FF9500', soft: '#FFE4EE' },
  { primary: '#EAB308', dark: '#CA8A04', secondary: '#32ADE6', soft: '#FEF9C3' },
  { primary: '#32ADE6', dark: '#0284C7', secondary: '#FF3B30', soft: '#E0F2FE' },
  { primary: '#FF3B30', dark: '#DC2626', secondary: '#FF2A85', soft: '#FFE4E2' },
];

export default function CampusThemeSync() {
  useEffect(() => {
    let idx = 0;
    const apply = (step: typeof CAMPUSE_CYCLE[number]) => {
      const root = document.documentElement.style;
      root.setProperty('--color-accent-primary', step.primary);
      root.setProperty('--color-accent-primary-dark', step.dark);
      root.setProperty('--color-accent-orange', step.secondary);
      root.setProperty('--color-border-focus', step.primary);
      root.setProperty('--color-text-accent', step.primary);
      root.setProperty('--color-live-soft', step.soft);
    };
    apply(CAMPUSE_CYCLE[0]);
    const timer = setInterval(() => {
      idx = (idx + 1) % CAMPUSE_CYCLE.length;
      apply(CAMPUSE_CYCLE[idx]);
    }, 4500);
    return () => clearInterval(timer);
  }, []);

  return null;
}
