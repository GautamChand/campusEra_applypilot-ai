'use client';

import { useEffect, useState } from 'react';
import { usePathname } from 'next/navigation';

const CAMPUSE_CYCLE = [
  { primary: '#FF2A85', dark: '#E51F52', secondary: '#FF9500', soft: '#FFE4EE' },
  { primary: '#EAB308', dark: '#CA8A04', secondary: '#32ADE6', soft: '#FEF9C3' },
  { primary: '#32ADE6', dark: '#0284C7', secondary: '#FF3B30', soft: '#E0F2FE' },
  { primary: '#FF3B30', dark: '#DC2626', secondary: '#FF2A85', soft: '#FFE4E2' },
];

const STEADY_BRAND = { primary: '#FF3569', dark: '#E51F52', secondary: '#F97316', soft: '#FFE1EA' };

export function useDarkMode() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem('ce_theme') === 'dark';
    setDark(saved);
    document.documentElement.classList.toggle('dark-mode', saved);
    const onSync = () => setDark(document.documentElement.classList.contains('dark-mode'));
    window.addEventListener('ce-theme-change', onSync);
    return () => window.removeEventListener('ce-theme-change', onSync);
  }, []);

  const toggle = () => {
    const next = !document.documentElement.classList.contains('dark-mode');
    document.documentElement.classList.toggle('dark-mode', next);
    localStorage.setItem('ce_theme', next ? 'dark' : 'light');
    setDark(next);
    window.dispatchEvent(new Event('ce-theme-change'));
  };

  return { dark, toggle };
}

export default function CampusThemeSync() {
  const pathname = usePathname();

  useEffect(() => {
    const savedDark = localStorage.getItem('ce_theme') === 'dark';
    document.documentElement.classList.toggle('dark-mode', savedDark);
  }, []);

  useEffect(() => {
    const root = document.documentElement.style;
    const apply = (step: typeof STEADY_BRAND) => {
      root.setProperty('--color-accent-primary', step.primary);
      root.setProperty('--color-accent-primary-dark', step.dark);
      root.setProperty('--color-accent-orange', step.secondary);
      root.setProperty('--color-border-focus', step.primary);
      root.setProperty('--color-text-accent', step.primary);
      root.setProperty('--color-live-soft', `color-mix(in srgb, ${step.primary} 14%, transparent)`);
    };

    const colorfulRoute = pathname === '/' || pathname === '/login' || pathname === '/signup';
    if (!colorfulRoute) {
      apply(STEADY_BRAND);
      return;
    }

    let idx = 0;
    apply(CAMPUSE_CYCLE[0]);
    const timer = setInterval(() => {
      idx = (idx + 1) % CAMPUSE_CYCLE.length;
      apply(CAMPUSE_CYCLE[idx]);
    }, 4200);
    return () => clearInterval(timer);
  }, [pathname]);

  return null;
}
