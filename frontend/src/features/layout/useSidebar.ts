import { useEffect, useState } from 'react';

const KEY = 'corpus.sidebar';

/** Typing areas keep Ctrl+B for themselves: on macOS it moves the cursor back. */
const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.closest('input, textarea, [contenteditable]') !== null;

/** Whether the left menu is collapsed, remembered in this browser. Ctrl+B toggles it. */
export function useSidebar() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(KEY) === 'collapsed');
  const toggle = () => setCollapsed((value) => !value);

  useEffect(() => {
    localStorage.setItem(KEY, collapsed ? 'collapsed' : 'expanded');
  }, [collapsed]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (event.key.toLowerCase() !== 'b' || event.repeat || typing(event.target)) return;
      event.preventDefault();
      toggle();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return { collapsed, toggle };
}
