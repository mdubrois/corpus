import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { subtle } from '../../shared/ui/styles';

export default function Pager({
  page,
  count,
  onChange,
}: {
  page: number;
  count: number;
  onChange: (page: number) => void;
}) {
  const { t } = useTranslation();
  if (count < 2) return null;
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        className={`${subtle} size-11 px-0`}
        aria-label={t('documents.previous')}
        disabled={page === 0}
        onClick={() => onChange(page - 1)}
      >
        <ChevronLeft size={18} aria-hidden="true" />
      </button>
      <span aria-live="polite" className="text-sm font-bold">
        {t('documents.page', { current: page + 1, total: count })}
      </span>
      <button
        type="button"
        className={`${subtle} size-11 px-0`}
        aria-label={t('documents.next')}
        disabled={page === count - 1}
        onClick={() => onChange(page + 1)}
      >
        <ChevronRight size={18} aria-hidden="true" />
      </button>
    </div>
  );
}
