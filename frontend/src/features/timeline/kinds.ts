import type { EntryKind } from '../../shared/api/types';

/** Kinds offered by the filter of the timeline and of the calendar. */
export const kinds: EntryKind[] = [
  'condition',
  'symptom',
  'note',
  'measurement',
  'medication',
  'food_supplement',
  'activity',
  'appointment',
  'analysis',
  'daily_summary',
  'reading',
];
