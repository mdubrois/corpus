import { describe, expect, it } from 'vitest';

import { importedAppointment } from '../../../tests/fixtures';
import { hourRange, placeInDay } from './dayHours';

const at = (time: string) => ({
  ...importedAppointment,
  id: time,
  date_time: new Date(`2026-01-20T${time}:00`).toISOString(), // local time
});
const places = (...times: string[]) =>
  placeInDay(times.map(at)).map(({ appointment, lane, lanes }) => [appointment.id, lane, lanes]);

describe('dayHours', () => {
  it('adds hours for early and late appointments', () => {
    expect(hourRange([])).toEqual({ first: 7, last: 21 });
    expect(hourRange([5 * 60 + 30, 21 * 60 + 15])).toEqual({ first: 5, last: 23 });
    expect(hourRange([23 * 60 + 30])).toEqual({ first: 7, last: 24 });
  });

  it('puts appointments that overlap side by side', () => {
    expect(places('09:00', '10:00')).toEqual([
      ['09:00', 0, 1],
      ['10:00', 0, 1],
    ]);
    expect(places('10:15', '09:00', '09:30', '14:00')).toEqual([
      ['09:00', 0, 2],
      ['09:30', 1, 2],
      ['10:15', 0, 2],
      ['14:00', 0, 1],
    ]);
  });

  it('keeps an appointment just before midnight whole', () => {
    expect(placeInDay([at('23:45')])[0]?.start).toBe(23 * 60);
  });
});
