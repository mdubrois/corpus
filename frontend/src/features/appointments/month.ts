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

/** Day ("2026-01-15") some days after another, or before it. */
export function addDays(day: string, count: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

/** Some days in a row, from the first one. */
export function daysFrom(first: string, count: number): string[] {
  return Array.from({ length: count }, (_, index) => addDays(first, index));
}

/** The week of a day. Weeks start on `firstDay`: 1 is Monday, 7 Sunday. */
export function weekOf(day: string, firstDay: number): string[] {
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay();
  return daysFrom(addDays(day, -((weekday - firstDay + 7) % 7)), 7);
}

/** Days of the full weeks that cover a month. */
export function weeksOf(month: string, firstDay: number): string[][] {
  const weeks: string[][] = [];
  let week = weekOf(`${month}-01`, firstDay);
  do {
    weeks.push(week);
    week = weekOf(addDays(week[0]!, 7), firstDay);
  } while (week[0]!.startsWith(month));
  return weeks;
}
