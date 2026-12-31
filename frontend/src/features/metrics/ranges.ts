/** Periods the metrics can be read over, in days. */
export const ranges = { week: 7, month: 30, quarter: 90, year: 365 } as const;
export type Range = keyof typeof ranges;
