import { useTranslation } from 'react-i18next';

import type { Entry } from '../../shared/api/types';
import { firstWeekday, formatDay, todayInput } from '../../shared/i18n/format';
import { useEntryText } from '../entries/useEntryText';
import { isUpcoming, weeksOf } from './month';

const SHOWN = 2; // entries named in a day; the others are counted

/** The days of a month. Those with entries can be chosen. */
export default function MonthGrid({
  month,
  byDay,
  selected,
  onSelect,
}: {
  month: string;
  byDay: Map<string, Entry[]>;
  selected: string | null;
  onSelect: (day: string) => void;
}) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const weeks = weeksOf(month, firstWeekday());
  const today = todayInput();

  return (
    <table className="h-full w-full table-fixed border-separate border-spacing-1">
      <caption className="sr-only">{formatDay(month, { month: 'long', year: 'numeric' })}</caption>
      <thead>
        <tr className="h-6">
          {weeks[0]?.map((day) => (
            <th
              key={day}
              scope="col"
              className="text-xs font-bold text-muted sm:ps-1.5 sm:text-start"
            >
              <span aria-hidden="true">{formatDay(day, { weekday: 'short' })}</span>
              <span className="sr-only">{formatDay(day, { weekday: 'long' })}</span>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {weeks.map((week) => (
          <tr key={week[0]} style={{ height: `${100 / weeks.length}%` }}>
            {week.map((day) => {
              const entries = byDay.get(day) ?? [];
              const number = (
                <span
                  className={`grid size-6 shrink-0 place-items-center rounded-full text-sm ${day === today ? 'bg-(--action) font-bold text-on-action' : day.startsWith(month) ? '' : 'text-muted'}`}
                >
                  {formatDay(day, { day: 'numeric' })}
                </span>
              );
              const cell =
                'absolute inset-0 flex flex-col items-center gap-0.5 overflow-hidden rounded-xl p-1 sm:items-stretch';
              return (
                <td
                  key={day}
                  aria-current={day === today ? 'date' : undefined}
                  className="relative h-14 p-0"
                >
                  {entries.length === 0 ? (
                    <div className={cell}>{number}</div>
                  ) : (
                    <button
                      type="button"
                      className={`glass-layer text-start hover:text-violet ${cell} ${day === selected ? 'ring-2 ring-violet' : ''}`}
                      aria-pressed={day === selected}
                      aria-label={`${formatDay(day, { dateStyle: 'full' })} · ${t('appointments.count', { count: entries.length })}`}
                      onClick={() => onSelect(day)}
                    >
                      <span className="flex items-center justify-between">
                        {number}
                        {entries.length > SHOWN && (
                          <span className="hidden px-1.5 text-xs text-muted sm:block">
                            +{entries.length - SHOWN}
                          </span>
                        )}
                      </span>
                      <span className="text-xs font-bold text-violet sm:hidden">
                        {entries.length}
                      </span>
                      {entries.slice(0, SHOWN).map((entry) => (
                        <span
                          key={entry.id}
                          className={`hidden shrink-0 truncate rounded-md px-1.5 text-xs sm:block ${isUpcoming(entry) ? 'bg-lavender font-bold text-violet' : 'text-muted'}`}
                        >
                          {entryText(entry).title}
                        </span>
                      ))}
                    </button>
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
