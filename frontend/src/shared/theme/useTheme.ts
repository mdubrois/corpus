import { useEffect, useSyncExternalStore } from 'react';

export const themes = ['light', 'lirk', 'dark'] as const;
export type Theme = (typeof themes)[number];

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

function current(): Theme {
  const saved = themes.find((theme) => theme === localStorage.getItem(KEY));
  return saved ?? (media().matches ? 'dark' : 'light');
}

function setTheme(theme: Theme): void {
  localStorage.setItem(KEY, theme);
  listeners.forEach((listener) => listener());
}

/** The saved theme, else light or dark as the system is set. Applies it to the page. */
export function useTheme() {
  const theme = useSyncExternalStore(subscribe, current);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return { theme, setTheme };
}
