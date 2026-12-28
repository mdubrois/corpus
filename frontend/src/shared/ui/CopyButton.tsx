import { Check, Copy, X } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { subtle } from './styles';

/** Copies a text, and says whether it worked. Give it a ``key`` if the text can change. */
export default function CopyButton({
  text,
  label,
  iconOnly = false,
  className = '',
}: {
  text: string;
  /** What is copied, when the page has several of these buttons. */
  label?: string;
  /** No text nor background: the label is for screen readers and on hover. */
  iconOnly?: boolean;
  className?: string;
}) {
  const { t } = useTranslation();
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const Icon = { idle: Copy, copied: Check, failed: X }[state];
  const name = label ?? t('common.copy');
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState('copied');
    } catch {
      setState('failed'); // no clipboard, or refused
    }
  };
  return (
    <button
      type="button"
      className={`${
        iconOnly
          ? 'inline-flex size-11 shrink-0 items-center justify-center text-muted hover:text-violet'
          : `${subtle} gap-1.5 text-xs`
      } ${className}`}
      title={iconOnly ? name : undefined}
      onClick={() => void copy()}
    >
      <Icon size={iconOnly ? 17 : 14} aria-hidden="true" />
      <span aria-live="polite" className={iconOnly ? 'sr-only' : undefined}>
        {state === 'copied'
          ? t('common.copied')
          : state === 'failed'
            ? t('common.copyFailed')
            : name}
      </span>
    </button>
  );
}
