import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { formatDay, todayInput } from '../../shared/i18n/format';
import { LoadError, Loading } from '../../shared/ui/States';
import { panel, sectionTitle, subtle, textAction } from '../../shared/ui/styles';
import { useAppointments } from '../entries/useEntries';
import EntryRow from '../timeline/EntryRow';
import { addMonths, dayOf, isUpcoming, type Appointment } from './month';
import MonthGrid from './MonthGrid';

/** Calendar of the appointments, with those of the month, or of the chosen day, below. */
export default function AppointmentsPage() {
  const { t } = useTranslation();
  const [month, setMonth] = useState(() => todayInput().slice(0, 7));
  const [chosenDay, setChosenDay] = useState<string | null>(null);
  const [showHidden, setShowHidden] = useState(false);
  const { data, error, isPending, isError, refetch } = useAppointments(showHidden);

  const byDay = new Map<string, Appointment[]>();
  for (const appointment of data ?? []) {
    const day = dayOf(appointment);
    byDay.set(day, [...(byDay.get(day) ?? []), appointment]);
  }
  // A day whose last appointment was moved, hidden or deleted is no longer chosen.
  const day = chosenDay && byDay.has(chosenDay) ? chosenDay : null;
  const shown = (data ?? []).filter((item) =>
    day ? dayOf(item) === day : dayOf(item).startsWith(month),
  );
  const groups = [
    { title: t('appointments.upcoming'), items: shown.filter(isUpcoming) },
    { title: t('appointments.past'), items: shown.filter((item) => !isUpcoming(item)).reverse() },
  ].filter(({ items }) => items.length > 0);

  const showMonth = (value: string) => {
    setMonth(value);
    setChosenDay(null);
  };
  const monthName = formatDay(month, { month: 'long', year: 'numeric' });

  return (
    <div className="space-y-5">
      <section className={`${panel} p-3 sm:p-6`} aria-label={t('nav.appointments')}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 aria-live="polite" className={`${sectionTitle} first-letter:uppercase`}>
            {monthName}
          </h2>
          <div className="flex gap-2">
            <button
              type="button"
              className={`${subtle} size-11 px-0`}
              aria-label={t('appointments.previousMonth')}
              onClick={() => showMonth(addMonths(month, -1))}
            >
              <ChevronLeft size={18} aria-hidden="true" />
            </button>
            <button
              type="button"
              className={subtle}
              onClick={() => showMonth(todayInput().slice(0, 7))}
            >
              {t('appointments.today')}
            </button>
            <button
              type="button"
              className={`${subtle} size-11 px-0`}
              aria-label={t('appointments.nextMonth')}
              onClick={() => showMonth(addMonths(month, 1))}
            >
              <ChevronRight size={18} aria-hidden="true" />
            </button>
          </div>
        </div>
        <MonthGrid
          month={month}
          byDay={byDay}
          selected={day}
          onSelect={(value) => setChosenDay(value === day ? null : value)}
        />
        <label className="mt-2 inline-flex min-h-11 items-center gap-3 text-sm">
          <input
            type="checkbox"
            className="accent-violet"
            checked={showHidden}
            onChange={(event) => setShowHidden(event.target.checked)}
          />
          {t('calendar.showHidden')}
        </label>
      </section>

      <section className={`${panel} p-5 sm:p-6`} aria-labelledby="list-heading">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="list-heading" className={`${sectionTitle} first-letter:uppercase`}>
            {day ? formatDay(day, { dateStyle: 'full' }) : monthName}
          </h2>
          {day && (
            <button type="button" className={textAction} onClick={() => setChosenDay(null)}>
              {t('appointments.wholeMonth')}
            </button>
          )}
        </div>
        {isPending && <Loading />}
        {isError && <LoadError error={error} onRetry={() => void refetch()} />}
        {data && groups.length === 0 && (
          <p className="py-4 text-sm text-muted">{t('appointments.empty')}</p>
        )}
        {groups.map(({ title, items }) => (
          <div key={title} className="mt-4">
            <h3 className="text-sm font-bold text-violet">{title}</h3>
            <ul className="divide-y divide-line">
              {items.map((item) => (
                <EntryRow key={item.id} entry={item} editable />
              ))}
            </ul>
          </div>
        ))}
      </section>
    </div>
  );
}
