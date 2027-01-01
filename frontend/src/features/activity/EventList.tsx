import { keepPreviousData, useInfiniteQuery, useMutation } from '@tanstack/react-query';
import { ArrowDown, ArrowUp, ArrowUpDown, Download } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { EventColumn, EventOrder, SecurityEvent, UserEvent } from '../../shared/api/types';
import { toCsv } from '../../shared/csv';
import { formatDate, todayInput } from '../../shared/i18n/format';
import { saveFile } from '../../shared/saveFile';
import { LoadError, Loading } from '../../shared/ui/States';
import { subtle } from '../../shared/ui/styles';
import SensitiveError from '../auth/SensitiveError';
import { useEventKinds } from './kinds';

const PAGE = 20;
const cell = 'px-3 py-2';

/** The owner is there only for an admin. */
type Event = SecurityEvent & Partial<Pick<UserEvent, 'user'>>;
interface Page {
  items: Event[];
  total: number;
}
type Owner = NonNullable<UserEvent['user']>;

/** Security events in a table, a page at a time. Sorted by the API: only it has them
 * all. */
export default function EventList({
  queryKey,
  load,
  loadAll,
  label,
  more,
  empty,
  onUser,
}: {
  queryKey: unknown[];
  load: (page: EventOrder & { limit: number; offset: number }) => Promise<Page>;
  /** For the file, which has more than what is shown. */
  loadAll: (order: EventOrder) => Promise<Page>;
  label: string;
  more: string;
  /** Said when there is none. */
  empty?: string;
  /** Shows whose events they are, and what to do when one is picked. */
  onUser?: (user: Owner) => void;
}) {
  const { t } = useTranslation();
  const kinds = useEventKinds();
  const [sort, setSort] = useState<EventColumn>('date');
  const [descending, setDescending] = useState(true);
  const order: EventOrder = {
    sort,
    descending,
    kind_order: sort === 'event' ? kinds.map(({ value }) => value) : [],
  };
  const events = useInfiniteQuery({
    queryKey: [...queryKey, order],
    queryFn: ({ pageParam }) => load({ ...order, limit: PAGE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((count, page) => count + page.items.length, 0);
      return last.items.length > 0 && loaded < last.total ? loaded : undefined;
    },
    placeholderData: keepPreviousData,
    staleTime: 0, // read again each time it is shown: it changes elsewhere
  });
  const columns: EventColumn[] = [
    'event',
    ...(onUser ? (['user'] as const) : []),
    'device',
    'date',
  ];
  const sortBy = (column: EventColumn) => {
    // The latest first is what one looks for; names start with A.
    setDescending(column === sort ? !descending : column === 'date');
    setSort(column);
  };
  const download = useMutation({
    mutationFn: () => loadAll(order),
    onSuccess: ({ items }) => {
      const header = [
        t('activity.columns.event'),
        ...(onUser ? [t('activity.columns.user'), t('activity.email')] : []),
        t('activity.columns.device'),
        t('activity.ip'),
        t('activity.columns.date'),
      ];
      const rows = items.map((event) => [
        t(`activity.kinds.${event.kind}`),
        ...(onUser ? [event.user?.name ?? t('userEvents.deletedUser'), event.user?.email] : []),
        event.device,
        event.ip,
        event.at,
      ]);
      const file = new Blob([toCsv([header, ...rows])], { type: 'text/csv;charset=utf-8' });
      saveFile(file, `corpus-${t('activity.fileName')}-${todayInput()}.csv`);
    },
  });
  if (events.isPending) return <Loading />;
  if (events.isError && !events.data)
    return <LoadError error={events.error} onRetry={() => void events.refetch()} />;
  // An event that arrives between two pages moves the last one to the next page.
  const items = new Map(
    events.data.pages.flatMap((page) => page.items).map((event) => [event.id, event]),
  );
  const exported = download.data;
  return (
    <>
      {items.size > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            className={subtle}
            disabled={download.isPending}
            onClick={() => download.mutate()}
          >
            <Download size={16} aria-hidden="true" />
            {t('activity.export')}
          </button>
          <p role="status" className="text-sm text-muted">
            {exported &&
              (exported.items.length < exported.total
                ? t('activity.exportedPart', {
                    count: exported.items.length,
                    total: exported.total,
                  })
                : t('activity.exported', { count: exported.total }))}
          </p>
        </div>
      )}
      <SensitiveError error={download.error} />
      {items.size > 0 && (
        // Scrolls alone on small screens; focusable, to scroll it with the keyboard.
        <div className="overflow-x-auto" role="region" aria-label={label} tabIndex={0}>
          <table aria-label={label} className="w-full text-start text-sm whitespace-nowrap">
            <thead className="border-b border-line text-xs text-muted">
              <tr>
                {columns.map((column) => {
                  const sorted = column === sort;
                  const Arrow = !sorted ? ArrowUpDown : descending ? ArrowDown : ArrowUp;
                  return (
                    <th
                      key={column}
                      scope="col"
                      aria-sort={sorted ? (descending ? 'descending' : 'ascending') : undefined}
                      className="px-3 text-start font-bold"
                    >
                      <button
                        type="button"
                        className={`inline-flex min-h-9 items-center gap-1 hover:text-ink ${sorted ? 'text-violet' : ''}`}
                        onClick={() => sortBy(column)}
                      >
                        {t(`activity.columns.${column}`)}
                        <Arrow size={14} aria-hidden="true" />
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {[...items.values()].map((event) => (
                <tr key={event.id}>
                  <th scope="row" className={`${cell} text-start font-bold`}>
                    {t(`activity.kinds.${event.kind}`)}
                  </th>
                  {onUser && (
                    <td className={cell}>
                      <OwnerCell user={event.user} onPick={onUser} />
                    </td>
                  )}
                  <td className={`${cell} text-muted`}>
                    {/* A deleted account leaves neither: nothing is missing. */}
                    {event.kind === 'account_deleted'
                      ? '—'
                      : [event.device ?? t('activity.unknownDevice'), event.ip]
                          .filter(Boolean)
                          .join(' · ')}
                  </td>
                  <td className={`${cell} text-muted tabular-nums`}>
                    <time dateTime={event.at}>
                      {formatDate(event.at, { dateStyle: 'medium', timeStyle: 'short' })}
                    </time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {empty && !items.size && <p className="py-4 text-sm text-muted">{empty}</p>}
      {events.isError && <LoadError error={events.error} onRetry={() => void events.refetch()} />}
      {events.hasNextPage && (
        <button
          type="button"
          className={subtle}
          disabled={events.isFetching}
          onClick={() => void events.fetchNextPage()}
        >
          {more}
        </button>
      )}
    </>
  );
}

function OwnerCell({
  user,
  onPick,
}: {
  user: UserEvent['user'] | undefined;
  onPick: (user: Owner) => void;
}) {
  const { t } = useTranslation();
  if (!user) return <span className="text-muted">{t('userEvents.deletedUser')}</span>;
  return (
    <button type="button" className="group" onClick={() => onPick(user)}>
      <span className="font-bold text-violet group-hover:underline">{user.name}</span>
      {user.email && <span className="text-muted"> {user.email}</span>}
    </button>
  );
}
