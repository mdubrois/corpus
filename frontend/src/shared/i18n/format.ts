import i18next from 'i18next';

import type { Currency } from '../api/types';

/** Locale-aware formatting. Dates are UTC in the API and shown in the local time zone. */
export function formatDate(value: string | Date, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(i18next.language, options).format(new Date(value));
}

/** A day without a time ("2026-01-15"): the same day in every time zone. */
export function formatDay(value: string, options: Intl.DateTimeFormatOptions): string {
  return formatDate(value, { ...options, timeZone: 'UTC' });
}

/** From a day to another: "28 Dec 2026 – 3 Jan 2027", without repeating what is the same. */
export function formatDayRange(first: string, last: string): string {
  return new Intl.DateTimeFormat(i18next.language, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).formatRange(new Date(first), new Date(last));
}

/** Day the weeks start on in the user's language: 1 is Monday, 7 Sunday. */
export function firstWeekday(): number {
  // Not in the TypeScript library yet, nor in every browser.
  const locale = new Intl.Locale(i18next.language) as Intl.Locale & {
    getWeekInfo?: () => { firstDay: number };
  };
  return locale.getWeekInfo?.().firstDay ?? 1;
}

export function formatNumber(value: number, digits = 0): string {
  return new Intl.NumberFormat(i18next.language, { maximumFractionDigits: digits }).format(value);
}

/** "€1.40", in the user's language. */
export function formatMoney(amount: number, currency: Currency): string {
  return new Intl.NumberFormat(i18next.language, { style: 'currency', currency }).format(amount);
}

/** "45%", in the user's language. */
export function formatPercent(ratio: number): string {
  return new Intl.NumberFormat(i18next.language, { style: 'percent' }).format(ratio);
}

/** "1.4 MB", in the user's language. In steps of 1024, like the limits of the backend. */
export function formatBytes(bytes: number): string {
  const units = ['kilobyte', 'megabyte', 'gigabyte'] as const;
  const step = bytes < 1024 ** 2 ? 0 : bytes < 1024 ** 3 ? 1 : 2;
  return new Intl.NumberFormat(i18next.language, {
    style: 'unit',
    unit: units[step],
    maximumFractionDigits: step === 0 ? 0 : 1,
  }).format(bytes && Math.max(bytes / 1024 ** (step + 1), 1));
}

/** "A, B and C", in the user's language. */
export function formatList(items: string[]): string {
  return new Intl.ListFormat(i18next.language, { type: 'conjunction' }).format(items);
}

/** The list cut in pieces, to render its items: ``index`` is that of an item, null for
 * what is between two. */
export function formatListParts(items: string[]): { value: string; index: number | null }[] {
  let next = 0;
  return new Intl.ListFormat(i18next.language, { type: 'conjunction' })
    .formatToParts(items)
    .map(({ type, value }) => ({ value, index: type === 'element' ? next++ : null }));
}

/** With an explicit sign, for changes. */
export function formatChange(value: number, digits = 0): string {
  return new Intl.NumberFormat(i18next.language, {
    maximumFractionDigits: digits,
    signDisplay: 'exceptZero',
  }).format(value);
}

/** Value of a datetime-local input, in local time. */
export function toLocalInput(value: string | Date): string {
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

/** Value of a date input: today, or some days ago, in local time. */
export function todayInput(daysAgo = 0): string {
  const date = new Date();
  date.setDate(date.getDate() - daysAgo);
  return toLocalInput(date).slice(0, 10);
}

/** First or last moment of the day of a date input, with the local offset. */
export function dayLimit(day: string, limit: 'start' | 'end'): string {
  const local = `${day}T${limit === 'start' ? '00:00:00.000' : '23:59:59.999'}`;
  const offset = -Math.trunc(new Date(local).getTimezoneOffset());
  const pad = (value: number) => String(Math.trunc(value)).padStart(2, '0');
  const minutes = Math.abs(offset);
  return `${local}${offset < 0 ? '-' : '+'}${pad(minutes / 60)}:${pad(minutes % 60)}`;
}
