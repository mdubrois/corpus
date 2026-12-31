import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import { formatBytes, formatPercent } from '../../shared/i18n/format';
import { LoadError, Loading } from '../../shared/ui/States';

const parts = ['documents', 'records', 'search_index', 'investigations'] as const;

/** The space that the data of the user takes, and what is left for documents. */
export default function StorageSection() {
  const { t } = useTranslation();
  // Read again each time it is shown: it changes elsewhere.
  const storage = useQuery({ queryKey: ['storage'], queryFn: api.storage, staleTime: 0 });
  if (storage.isPending) return <Loading />;
  if (storage.isError)
    return <LoadError error={storage.error} onRetry={() => void storage.refetch()} />;
  const usage = storage.data;
  const ratio = usage.documents / usage.documents_limit;
  return (
    <article className="space-y-4 rounded-xl border border-line p-4">
      <div>
        <h4 className="text-sm text-muted">{t('storage.total')}</h4>
        <p className="font-display text-2xl font-extrabold tabular-nums">
          {formatBytes(usage.total)}
        </p>
      </div>
      <dl className="space-y-2 text-sm">
        {parts.map((part) => (
          <div key={part} className="flex justify-between gap-4">
            <dt className="text-muted">{t(`storage.${part}`)}</dt>
            <dd className="shrink-0 font-bold tabular-nums">{formatBytes(usage[part])}</dd>
          </div>
        ))}
      </dl>
      <div className="space-y-2 text-sm">
        {/* The text below says the same. */}
        <div aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-lavender">
          <div
            className={`h-full rounded-full ${ratio >= 1 ? 'bg-danger' : 'bg-violet'}`}
            style={{ width: `${Math.min(ratio, 1) * 100}%` }}
          />
        </div>
        <p>
          {t('storage.ofLimit', {
            used: formatBytes(usage.documents),
            limit: formatBytes(usage.documents_limit),
            percent: formatPercent(ratio),
          })}
        </p>
        {ratio >= 1 && <p className="font-bold text-danger">{t('storage.full')}</p>}
      </div>
      <p className="text-xs text-muted">{t('storage.hint')}</p>
    </article>
  );
}
