import type { Entry } from '../../shared/api/types';
import { toLocalInput } from '../../shared/i18n/format';
import { entryDate } from '../entries/entryDate';

/** Height given to an entry, in minutes: only its start is known. */
export const SLOT = 60;

/** Hours always shown; entries outside of them add theirs. */
const [FIRST, LAST] = [7, 21];

/** Minutes since midnight, in local time. */
export function minutesOf(value: string | Date): number {
  const [hours, minutes] = toLocalInput(value).slice(11).split(':').map(Number);
  return hours! * 60 + minutes!;
}

/** First and last hour to show, so that every start given (in minutes) has its place. */
export function hourRange(starts: number[]): { first: number; last: number } {
  return {
    first: Math.min(FIRST, ...starts.map((start) => Math.floor(start / 60))),
    last: Math.min(24, Math.max(LAST, ...starts.map((start) => Math.ceil((start + SLOT) / 60)))),
  };
}

export interface Placed {
  entry: Entry;
  start: number;
  /** Place among the entries that overlap, and how many share the width. */
  lane: number;
  lanes: number;
}

/** Timed entries of a day, with those that overlap side by side. */
export function placeInDay(entries: Entry[]): Placed[] {
  const sorted = entries
    // One in the last hour stays whole, just above midnight.
    .map((entry) => ({
      entry,
      start: Math.min(minutesOf(entryDate(entry)), 24 * 60 - SLOT),
    }))
    .sort((a, b) => a.start - b.start);
  const placed: Placed[] = [];
  let group: Placed[] = [];
  let ends: number[] = []; // of the last entry of each lane of the group
  for (const item of sorted) {
    if (ends.every((end) => end <= item.start)) [group, ends] = [[], []];
    const free = ends.findIndex((end) => end <= item.start);
    const lane = free === -1 ? ends.length : free;
    ends[lane] = item.start + SLOT;
    group.push({ ...item, lane, lanes: 1 });
    placed.push(group.at(-1)!);
    for (const other of group) other.lanes = ends.length;
  }
  return placed;
}
