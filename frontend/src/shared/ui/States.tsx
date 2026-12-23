import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { useErrorText } from './useErrorText';
import { subtle } from './styles';

export function Loading() {
  const { t } = useTranslation();
  return (
    <p role="status" className="py-4 text-sm text-muted">
      {t('common.loading')}
    </p>
  );
}

export function FormError({ error, children }: { error: unknown; children?: ReactNode }) {
  const errorText = useErrorText();
  if (!error) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-(--chart-heart) px-4 py-3 text-sm font-bold"
    >
      {errorText(error)}
      {children}
    </div>
  );
}

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="py-3">
      <FormError error={error}>
        <button type="button" className={subtle} onClick={onRetry}>
          {t('common.retry')}
        </button>
      </FormError>
    </div>
  );
}

export function ComingSoon() {
  const { t } = useTranslation();
  return (
    <span className="rounded-full bg-lavender px-3 py-1.5 text-xs font-bold text-violet">
      {t('common.soon')}
    </span>
  );
}
