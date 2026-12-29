import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { formatDate, formatDay, todayInput } from '../../shared/i18n/format';
import { useEntryText } from '../entries/useEntryText';
import { hourRange, minutesOf, placeInDay, SLOT } from './dayHours';
import { isUpcoming, type Appointment } from './month';

/** The current time, updated every minute. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

/** Some days side by side, with their appointments at their time of the day. */
export default function DaysGrid({
  days,
  byDay,
  onOpen,
}: {
  days: string[];
  byDay: Map<string, Appointment[]>;
  onOpen: (appointment: Appointment) => void;
}) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const now = useNow();
  const today = todayInput();

  const columns = days.map((day) => {
    const appointments = byDay.get(day) ?? [];
    return {
      day,
      allDay: appointments.filter((item) => item.all_day),
      timed: placeInDay(appointments.filter((item) => !item.all_day)),
    };
  });
  const { first, last } = hourRange(
    columns.flatMap(({ timed }) => timed.map(({ start }) => start)),
  );
  const hours = Array.from({ length: last - first }, (_, index) => first + index);
  const percent = (minutes: number) => `${(minutes / ((last - first) * 60)) * 100}%`;
  const top = (minutes: number) => percent(minutes - first * 60);
  const nowMinutes = minutesOf(now);
  const nowShown = nowMinutes >= first * 60 && nowMinutes < last * 60;

  const template = { gridTemplateColumns: `3rem repeat(${days.length}, minmax(0, 1fr))` };
  const look = (appointment: Appointment) =>
    `overflow-hidden rounded-md border border-line px-1.5 text-start text-xs leading-[15px] hover:text-violet ${isUpcoming(appointment) ? 'bg-lavender font-bold text-violet' : 'bg-canvas text-muted'}`;
  const label = (appointment: Appointment, day: string) =>
    [
      entryText(appointment).title,
      formatDay(day, { dateStyle: 'full' }),
      appointment.all_day
        ? t('appointments.allDay')
        : formatDate(appointment.date_time, { timeStyle: 'short' }),
    ].join(' · ');

  return (
    <div className="mt-3 flex min-h-0 flex-1 flex-col md:overflow-y-auto">
      <div className={`grid shrink-0 pb-1`} style={template}>
        <span />
        {days.map((day) => (
          <div
            key={day}
            aria-current={day === today ? 'date' : undefined}
            className="flex flex-wrap items-center justify-center gap-x-1.5 text-xs font-bold text-muted"
          >
            <span aria-hidden="true">{formatDay(day, { weekday: 'short' })}</span>
            <span
              aria-hidden="true"
              className={`grid size-7 place-items-center rounded-full text-sm ${day === today ? 'bg-(--action) text-on-action' : 'text-ink'}`}
            >
              {formatDay(day, { day: 'numeric' })}
            </span>
            <span className="sr-only">{formatDay(day, { dateStyle: 'full' })}</span>
          </div>
        ))}
      </div>
      {columns.some(({ allDay }) => allDay.length > 0) && (
        <div className={`grid max-h-20 shrink-0 overflow-y-auto pb-1`} style={template}>
          <span className="pe-2 text-end text-[11px] leading-4 text-muted">
            {t('appointments.allDay')}
          </span>
          {columns.map(({ day, allDay }) => (
            <div key={day} className="flex min-w-0 flex-col gap-0.5 px-0.5">
              {allDay.map((appointment) => (
                <button
                  key={appointment.id}
                  type="button"
                  aria-haspopup="dialog"
                  aria-label={label(appointment, day)}
                  title={entryText(appointment).title}
                  className={`${look(appointment)} min-h-6 shrink-0 truncate`}
                  onClick={() => onOpen(appointment)}
                >
                  {entryText(appointment).title}
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
      <div
        className={`grid relative flex-1 border-t border-line`}
        style={{ ...template, minHeight: `${hours.length * 1.5}rem` }}
      >
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {hours.map((hour) => (
            <div
              key={hour}
              className="absolute inset-x-0 border-t border-line first:border-t-0"
              style={{ top: top(hour * 60) }}
            >
              <span className="block w-12 pe-2 text-end text-[11px] leading-4 text-muted">
                {formatDate(new Date(2026, 0, 1, hour), { timeStyle: 'short' })}
              </span>
            </div>
          ))}
        </div>
        <span />
        {columns.map(({ day, timed }) => (
          <div key={day} className="relative border-s border-line">
            {/* In a low slot, the time wraps out of sight instead of being cut. */}
            {timed.map(({ appointment, start, lane, lanes }) => (
              <button
                key={appointment.id}
                type="button"
                aria-haspopup="dialog"
                aria-label={label(appointment, day)}
                title={label(appointment, day)}
                className={`${look(appointment)} absolute flex flex-col flex-wrap content-start gap-x-2`}
                style={{
                  top: top(start),
                  height: percent(SLOT),
                  left: `${(lane / lanes) * 100}%`,
                  width: `${100 / lanes}%`,
                }}
                onClick={() => onOpen(appointment)}
              >
                <span className="w-full truncate">{entryText(appointment).title}</span>
                <span className="w-full truncate font-normal">
                  {formatDate(appointment.date_time, { timeStyle: 'short' })}
                </span>
              </button>
            ))}
            {day === today && nowShown && (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute inset-x-0 border-t-2 border-danger"
                style={{ top: top(nowMinutes) }}
              />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
