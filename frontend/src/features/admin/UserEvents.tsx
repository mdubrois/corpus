import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { EventKind } from '../../shared/api/types';
import { toLimits } from '../../shared/period/period';
import PeriodFields from '../../shared/period/PeriodFields';
import { usePeriod } from '../../shared/period/usePeriod';
import SearchInput from '../../shared/ui/SearchInput';
import { panel, sectionTitle, subtle } from '../../shared/ui/styles';
import { useDebounced } from '../../shared/ui/useDebounced';
import EventList from '../activity/EventList';
import { useEventKinds } from '../activity/kinds';
import { searchFor } from './useUsers';

/** What happened on the accounts, filtered by user, event and date. */
export default function UserEvents({
  name,
  onName,
}: {
  name: string;
  onName: (name: string) => void;
}) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<EventKind | null>(null);
  const kinds = useEventKinds();
  const dates = usePeriod();
  // Requests wait for a pause: a date typed by hand goes through many others.
  const typed = useDebounced(name.trim());
  const range = useDebounced(dates.range);
  const filter = { name: typed, kind, ...toLimits(range) };
  return (
    <section className={`${panel} space-y-3 p-5 sm:p-6`} aria-labelledby="events-title">
      <h2 id="events-title" className={sectionTitle}>
        {t('userEvents.title')}
      </h2>
      <p className="text-sm text-muted">{t('userEvents.text')}</p>
      <div role="search" className="flex flex-wrap items-end gap-2">
        <SearchInput label={t('userEvents.search')} value={name} onChange={onName} />
        <select
          aria-label={t('userEvents.kind')}
          className={`${subtle} max-w-full sm:max-w-60`}
          value={kind ?? ''}
          onChange={(event) => setKind((event.target.value || null) as EventKind | null)}
        >
          <option value="">{t('userEvents.anyKind')}</option>
          {kinds.map(({ value, text }) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
        <PeriodFields {...dates} />
      </div>
      <EventList
        queryKey={['user-events', filter]}
        load={(page) => api.searchUserEvents({ ...filter, ...page })}
        loadAll={(order) => api.exportUserEvents({ ...filter, ...order })}
        label={t('userEvents.list')}
        more={t('userEvents.more')}
        empty={t('userEvents.noMatch')}
        onUser={(user) => onName(searchFor(user))}
      />
    </section>
  );
}
