import { ArrowRight } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { EntryKind } from '../../shared/api/types';
import { LoadError, Loading } from '../../shared/ui/States';
import { control, panel, sectionTitle, subtle, textAction } from '../../shared/ui/styles';
import { useDebounced } from '../../shared/ui/useDebounced';
import { MAX_PAGE, useConditions, useEntries } from '../entries/useEntries';
import EntryRow from './EntryRow';
import { toLimits, type Period, type Range } from './period';
import PeriodFields from './PeriodFields';

const kinds: EntryKind[] = [
  'condition',
  'symptom',
  'note',
  'measurement',
  'medication',
  'food_supplement',
  'activity',
  'appointment',
  'analysis',
  'daily_summary',
  'reading',
];
const PAGE = 25;

export default function TimelinePanel({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<EntryKind | null>(null);
  const [limit, setLimit] = useState(compact ? 3 : PAGE);
  const [showHidden, setShowHidden] = useState(false);
  const [name, setName] = useState('');
  const [period, setPeriod] = useState<Period>('all');
  const [range, setRange] = useState<Range>({ from: '', to: '' });
  const [chosenCondition, setChosenCondition] = useState<string | null>(null);
  // Requests wait for a pause: a date typed by hand goes through many others.
  const typed = useDebounced(name.trim());
  const { from, to } = useDebounced(range);
  const conditions = useConditions(!compact);
  // One that was deleted in the meantime no longer filters.
  const condition = conditions.some(({ id }) => id === chosenCondition) ? chosenCondition : null;
  const filtered = Boolean(typed || from || to || condition);
  const filter = filtered
    ? { name: typed, ...toLimits({ from, to }), condition_id: condition }
    : null;
  const entries = useEntries(kind, limit, showHidden, filter);

  return (
    <section className={`${panel} p-5 sm:p-6`} aria-labelledby="timeline-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="timeline-heading" className={sectionTitle}>
            {t(compact ? 'timeline.recent' : 'nav.timeline')}
          </h2>
          <p className="mt-1 text-sm text-muted">{t('timeline.subtitle')}</p>
        </div>
        {compact && (
          <Link to="/timeline" className={textAction}>
            {t('timeline.open')}
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        )}
      </div>
      {!compact && (
        <div role="search" className="mt-4 flex flex-wrap items-end gap-2">
          <input
            type="search"
            aria-label={t('timeline.searchName')}
            placeholder={t('timeline.searchName')}
            className={`${control} min-w-52 flex-1 basis-52`}
            maxLength={200}
            autoComplete="off"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <select
            aria-label={t('timeline.filter')}
            className={subtle}
            value={kind ?? ''}
            onChange={(event) => setKind((event.target.value || null) as EntryKind | null)}
          >
            <option value="">{t('timeline.everything')}</option>
            {kinds.map((key) => (
              <option key={key} value={key}>
                {t(`kind.${key}`)}
              </option>
            ))}
          </select>
          {conditions.length > 0 && (
            <select
              aria-label={t('timeline.condition')}
              className={`${subtle} max-w-full sm:max-w-60`}
              value={condition ?? ''}
              onChange={(event) => setChosenCondition(event.target.value || null)}
            >
              <option value="">{t('timeline.anyCondition')}</option>
              {conditions.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name || t('kind.condition')}
                </option>
              ))}
            </select>
          )}
          <PeriodFields
            period={period}
            range={range}
            onChange={(chosen, days) => {
              setPeriod(chosen);
              setRange(days);
            }}
          />
        </div>
      )}
      {!compact && (kind === null || kind === 'appointment') && (
        <label className="mt-2 inline-flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            className="accent-violet"
            checked={showHidden}
            onChange={(event) => setShowHidden(event.target.checked)}
          />
          {t('calendar.showHidden')}
        </label>
      )}
      {entries.isPending && <Loading />}
      {entries.isError && (
        <LoadError error={entries.error} onRetry={() => void entries.refetch()} />
      )}
      {entries.data && (
        <ul className="mt-3 divide-y divide-line">
          {entries.data.items.map((entry) => (
            <EntryRow key={entry.id} entry={entry} editable={!compact} />
          ))}
          {!entries.data.items.length && (
            <li className="py-4 text-sm text-muted">
              {t(filtered ? 'timeline.noMatch' : 'timeline.empty')}
            </li>
          )}
        </ul>
      )}
      {!compact && entries.data && entries.data.total > limit && limit < MAX_PAGE && (
        <button
          type="button"
          className={`mt-3 ${subtle}`}
          onClick={() => setLimit((current) => Math.min(MAX_PAGE, current + PAGE))}
        >
          {t('timeline.more')}
        </button>
      )}
    </section>
  );
}
