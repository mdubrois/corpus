import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Entry, EntryKind } from '../../shared/api/types';
import { firstWeekday, formatDay, formatDayRange, todayInput } from '../../shared/i18n/format';
import { LoadError, Loading } from '../../shared/ui/States';
import { panel, sectionTitle, subtle, textAction } from '../../shared/ui/styles';
import { useCalendarEntries } from '../entries/useEntries';
import EntryDetails from '../timeline/EntryDetails';
import EntryRow from '../timeline/EntryRow';
import { kinds } from '../timeline/kinds';
import DaysGrid from './DaysGrid';
import { addDays, addMonths, dayOf, daysFrom, isUpcoming, weekOf, weeksOf } from './month';
import MonthGrid from './MonthGrid';

const views = ['month', 'week', 'threeDays'] as const;
type View = (typeof views)[number];
const VIEW_KEY = 'corpus.calendarView';

/** What is left of the window under the title: the calendar is seen whole. */
const calendarHeight = 'md:h-[calc(100dvh-8rem)] md:min-h-[26rem]';
const listHeight = 'xl:h-[calc(100dvh-8rem)] xl:min-h-[26rem]';

/** Calendar of the entries of the timeline by month, week or 3 days, with the list of
 * those shown. */
export default function AppointmentsPage() {
  const { t } = useTranslation();
  const [view, setView] = useState<View>(
    () => views.find((item) => item === localStorage.getItem(VIEW_KEY)) ?? 'month',
  );
  const [anchor, setAnchor] = useState(() => todayInput()); // a day of the period shown
  const [chosenDay, setChosenDay] = useState<string | null>(null); // in the month only
  const [opened, setOpened] = useState<Entry | null>(null);
  const [showHidden, setShowHidden] = useState(false);
  const [kind, setKind] = useState<EntryKind | null>(null);
  const month = anchor.slice(0, 7);
  const days = view === 'week' ? weekOf(anchor, firstWeekday()) : daysFrom(anchor, 3);
  // The month also shows the days of the months around it, in its first and last weeks.
  const grid = view === 'month' ? weeksOf(month, firstWeekday()).flat() : days;
  const { data, error, isPending, isError, refetch } = useCalendarEntries(kind, showHidden, {
    from: grid[0]!,
    to: grid.at(-1)!,
  });

  const byDay = new Map<string, Entry[]>();
  for (const entry of data ?? []) {
    const day = dayOf(entry);
    byDay.set(day, [...(byDay.get(day) ?? []), entry]);
  }
  // A day whose last entry was moved, hidden or deleted is no longer chosen.
  const day = chosenDay && byDay.has(chosenDay) ? chosenDay : null;
  const shown = (data ?? []).filter((item) => {
    if (view !== 'month') return days.includes(dayOf(item));
    return day ? dayOf(item) === day : dayOf(item).startsWith(month);
  });
  const groups = [
    { title: t('appointments.upcoming'), items: shown.filter(isUpcoming) },
    { title: t('appointments.past'), items: shown.filter((item) => !isUpcoming(item)).reverse() },
  ].filter(({ items }) => items.length > 0);

  const showDay = (value: string) => {
    setAnchor(value);
    setChosenDay(null);
  };
  const move = (direction: 1 | -1) => {
    if (view !== 'month') return showDay(addDays(anchor, direction * days.length));
    const target = addMonths(month, direction);
    const today = todayInput();
    // Back in the current month, the other views start from today.
    showDay(today.startsWith(target) ? today : `${target}-01`);
  };
  const changeView = (value: View) => {
    localStorage.setItem(VIEW_KEY, value);
    setView(value);
    showDay(day ?? anchor);
  };
  const period =
    view === 'month'
      ? formatDay(month, { month: 'long', year: 'numeric' })
      : formatDayRange(days[0]!, days.at(-1)!);

  return (
    <div className="grid gap-5 xl:-mb-9 xl:grid-cols-[minmax(0,1fr)_320px]">
      <section
        className={`${panel} flex flex-col p-3 sm:p-4 ${calendarHeight}`}
        aria-label={t('nav.appointments')}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 aria-live="polite" className={`${sectionTitle} first-letter:uppercase`}>
            {period}
          </h2>
          <div className="flex flex-wrap gap-2">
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
            <div
              role="group"
              aria-label={t('appointments.view')}
              className="glass-layer flex rounded-full"
            >
              {views.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-pressed={item === view}
                  className={`min-h-11 rounded-full px-3 text-sm font-bold ${item === view ? 'bg-(--action) text-on-action' : 'text-muted hover:text-violet'}`}
                  onClick={() => changeView(item)}
                >
                  {t(`appointments.${item}`)}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                className={`${subtle} size-11 px-0`}
                aria-label={t(`appointments.previous.${view}`)}
                onClick={() => move(-1)}
              >
                <ChevronLeft size={18} aria-hidden="true" />
              </button>
              <button type="button" className={subtle} onClick={() => showDay(todayInput())}>
                {t('appointments.today')}
              </button>
              <button
                type="button"
                className={`${subtle} size-11 px-0`}
                aria-label={t(`appointments.next.${view}`)}
                onClick={() => move(1)}
              >
                <ChevronRight size={18} aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
        {view === 'month' ? (
          <div className="mt-2 min-h-0 flex-1">
            <MonthGrid
              month={month}
              byDay={byDay}
              selected={day}
              onSelect={(value) => setChosenDay(value === day ? null : value)}
            />
          </div>
        ) : (
          <DaysGrid days={days} byDay={byDay} onOpen={setOpened} />
        )}
      </section>

      <section
        className={`${panel} flex flex-col p-4 ${listHeight}`}
        aria-labelledby="list-heading"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="list-heading" className={`${sectionTitle} first-letter:uppercase`}>
            {view === 'month' && day ? formatDay(day, { dateStyle: 'full' }) : period}
          </h2>
          {view === 'month' && day && (
            <button type="button" className={textAction} onClick={() => setChosenDay(null)}>
              {t('appointments.wholeMonth')}
            </button>
          )}
        </div>
        {(kind === null || kind === 'appointment') && (
          <label className="inline-flex min-h-11 shrink-0 items-center gap-3 text-sm">
            <input
              type="checkbox"
              className="accent-violet"
              checked={showHidden}
              onChange={(event) => setShowHidden(event.target.checked)}
            />
            {t('calendar.showHidden')}
          </label>
        )}
        <div className="min-h-0 flex-1 overflow-y-auto">
          {isPending && <Loading />}
          {isError && <LoadError error={error} onRetry={() => void refetch()} />}
          {data && groups.length === 0 && (
            <p className="py-4 text-sm text-muted">
              {t(view === 'month' ? 'appointments.empty' : 'appointments.emptyPeriod')}
            </p>
          )}
          {groups.map(({ title, items }) => (
            <div key={title} className="mt-2">
              <h3 className="text-sm font-bold text-violet">{title}</h3>
              <ul className="divide-y divide-line">
                {items.map((item) => (
                  <EntryRow key={item.id} entry={item} editable />
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
      {opened && <EntryDetails entry={opened} onClose={() => setOpened(null)} />}
    </div>
  );
}
