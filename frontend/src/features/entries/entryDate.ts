import type { Entry } from '../../shared/api/types';
import { formatDate, formatDay } from '../../shared/i18n/format';

/** When an entry happened or started. Some kinds have a day only, without a time. */
export function entryDate(entry: Entry): string {
  if ('start_date' in entry) return entry.start_date;
  if ('date' in entry) return entry.date;
  // When it was added. Always known: documents came after the dates of creation.
  if (entry.kind === 'document') return entry.created_at ?? '';
  return 'start_time' in entry ? entry.start_time : entry.date_time;
}

/** Whether it has a day only, without a time. */
export const isDayOnly = (entry: Entry): boolean =>
  'start_date' in entry || 'date' in entry || (entry.kind === 'appointment' && entry.all_day);

export function formatEntryDate(entry: Entry): string {
  const format = isDayOnly(entry) ? formatDay : formatDate;
  return format(entryDate(entry), { day: 'numeric', month: 'short' });
}
