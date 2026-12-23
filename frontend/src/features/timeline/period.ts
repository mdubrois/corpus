import { dayLimit, todayInput } from '../../shared/i18n/format';

const DAYS = { week: 7, month: 30, quarter: 90, year: 365 };

export const periods = ['all', 'week', 'month', 'quarter', 'year', 'custom'] as const;
export type Period = (typeof periods)[number];

/** Days of date inputs, both included. Empty: no limit on that side. */
export interface Range {
  from: string;
  to: string;
}

/** The days of a preset, up to today. "custom" starts from the range shown until then. */
export function rangeOf(period: Period, current: Range): Range {
  if (period === 'custom') return current;
  if (period === 'all') return { from: '', to: '' };
  return { from: todayInput(DAYS[period]), to: todayInput() };
}

export const toLimits = ({ from, to }: Range) => ({
  start: from ? dayLimit(from, 'start') : null,
  end: to ? dayLimit(to, 'end') : null,
});
