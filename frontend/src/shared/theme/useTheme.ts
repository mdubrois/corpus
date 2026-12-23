import { useEffect, useSyncExternalStore } from 'react';

const KEY = 'corpus.theme';
const media = () => window.matchMedia('(prefers-color-scheme: dark)');
const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  const query = media();
  listeners.add(listener);
  query.addEventListener('change', listener);
  return () => {
    listeners.delete(listener);
    query.removeEventListener('change', listener);
  };
}

function isDark(): boolean {
  const saved = localStorage.getItem(KEY);
  return saved ? saved === 'dark' : media().matches;
}

/** Light or dark: the saved choice, else the system setting. */
export function useTheme() {
  const dark = useSyncExternalStore(subscribe, isDark);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  }, [dark]);
  const toggle = () => {
    localStorage.setItem(KEY, dark ? 'light' : 'dark');
    listeners.forEach((listener) => listener());
  };
  return { dark, toggle };
}
