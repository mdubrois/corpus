import type { Entry } from '../../shared/api/types';
import { toLocalInput, todayInput } from '../../shared/i18n/format';

export type Appointment = Extract<Entry, { kind: 'appointment' }>;

/** Day of an appointment ("2026-01-15"): the local one, except when it has no time. */
export function dayOf({ date_time, all_day }: Appointment): string {
  return (all_day ? new Date(date_time).toISOString() : toLocalInput(date_time)).slice(0, 10);
}

/** Without a time, an appointment is upcoming until its day is over. */
export function isUpcoming(appointment: Appointment): boolean {
  return appointment.all_day
    ? dayOf(appointment) >= todayInput()
    : Date.parse(appointment.date_time) >= Date.now();
}

/** Month ("2026-01") some months after another, or before it. */
export function addMonths(month: string, count: number): string {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 7);
}

/** Days of the full weeks that cover a month. Weeks start on `firstDay`: 1 is Monday, 7 Sunday. */
export function weeksOf(month: string, firstDay: number): string[][] {
  const day = new Date(`${month}-01T00:00:00Z`);
  day.setUTCDate(1 - ((day.getUTCDay() - firstDay + 7) % 7));
  const weeks: string[][] = [];
  do {
    weeks.push(
      Array.from({ length: 7 }, () => {
        const value = day.toISOString().slice(0, 10);
        day.setUTCDate(day.getUTCDate() + 1);
        return value;
      }),
    );
  } while (day.toISOString().slice(0, 7) === month);
  return weeks;
}
