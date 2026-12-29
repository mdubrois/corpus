import { describe, expect, it } from 'vitest';

import { importedAppointment } from '../../../tests/fixtures';
import { todayInput } from '../../shared/i18n/format';
import { addDays, addMonths, dayOf, isUpcoming, weekOf, weeksOf } from './month';

describe('month', () => {
  it('covers the month with full weeks, from the first day of the locale', () => {
    const french = weeksOf('2026-01', 1);
    expect(french).toHaveLength(5);
    expect(french[0]?.[0]).toBe('2025-12-29');
    expect(french.at(-1)?.at(-1)).toBe('2026-02-01');
    expect(weeksOf('2026-01', 7)[0]?.[0]).toBe('2025-12-28');
    // Exactly four weeks: no empty week around them.
    expect(weeksOf('2027-02', 1)).toHaveLength(4);
  });

  it('gives the week of a day, from the first day of the locale', () => {
    expect(weekOf('2026-01-01', 1)[0]).toBe('2025-12-29');
    expect(weekOf('2026-01-04', 1).at(-1)).toBe('2026-01-04');
    expect(weekOf('2026-01-04', 7)[0]).toBe('2026-01-04');
    expect(addDays('2026-01-01', -3)).toBe('2025-12-29');
  });

  it('changes year', () => {
    expect(addMonths('2026-12', 1)).toBe('2027-01');
    expect(addMonths('2026-01', -1)).toBe('2025-12');
  });

  it('keeps the day of an appointment without a time, upcoming until it is over', () => {
    const allDay = (day: string) => ({
      ...importedAppointment,
      all_day: true,
      date_time: `${day}T00:00:00Z`,
    });
    expect(dayOf(allDay('2026-01-20'))).toBe('2026-01-20');
    expect(isUpcoming(allDay(todayInput()))).toBe(true);
    expect(isUpcoming(allDay(todayInput(1)))).toBe(false);
  });
});
