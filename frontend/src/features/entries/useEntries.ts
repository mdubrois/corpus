import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { api } from '../../shared/api/endpoints';
import type {
  Entry,
  EntryKind,
  EntryRequest,
  EntrySearch,
  PlacedEntry,
} from '../../shared/api/types';
import { toLimits, type Range } from '../../shared/period/period';
import { entryDate } from './entryDate';

/** Largest page the API accepts. */
export const MAX_PAGE = 100;

/** What narrows a list, besides the kind. */
export type EntryFilter = Pick<EntrySearch, 'name' | 'start' | 'end' | 'condition_id'>;

const entriesQuery = (
  kind: EntryKind | null = null,
  limit = MAX_PAGE,
  includeHidden = false,
  filter: EntryFilter | null = null,
) =>
  queryOptions({
    queryKey: ['entries', kind, limit, includeHidden, filter],
    queryFn: () =>
      filter
        ? api.searchEntries({ kind, limit, offset: 0, include_hidden: includeHidden, ...filter })
        : api.entries(kind, limit, 0, includeHidden),
  });

/** Hidden appointments are left out unless asked for. */
export function useEntries(...query: Parameters<typeof entriesQuery>) {
  return useQuery({ ...entriesQuery(...query), placeholderData: keepPreviousData });
}

/** Kinds that can be placed on the body. */
export const placedKinds = ['symptom', 'condition', 'note'] as const;

const isPlaced = (entry: Entry): entry is PlacedEntry =>
  (placedKinds as readonly EntryKind[]).includes(entry.kind) &&
  'zone' in entry &&
  Boolean(entry.zone);

export async function allEntries(kind: EntryKind | null, includeHidden = false): Promise<Entry[]> {
  const items: Entry[] = [];
  for (;;) {
    const page = await api.entries(kind, MAX_PAGE, items.length, includeHidden);
    items.push(...page.items);
    if (page.items.length === 0 || items.length >= page.total) return items;
  }
}

/** Every entry except daily summaries, which have no links. Hidden ones included. */
export function useAllEntries() {
  return useQuery({ queryKey: ['entries', 'all'], queryFn: () => allEntries(null, true) });
}

/** Every appointment, past and upcoming, earliest first. */
export function useAppointments(includeHidden: boolean) {
  return useQuery({
    queryKey: ['entries', 'appointments', includeHidden],
    queryFn: async () => {
      const entries = await allEntries('appointment', includeHidden);
      return entries
        .filter((entry) => entry.kind === 'appointment')
        .sort((a, b) => Date.parse(a.date_time) - Date.parse(b.date_time));
    },
    placeholderData: keepPreviousData,
  });
}

/** The entries of the timeline that happened or started in these days, earliest first.
 * Without a kind, the timeline leaves out daily summaries, readings and documents. */
export function useCalendarEntries(kind: EntryKind | null, includeHidden: boolean, days: Range) {
  return useQuery({
    queryKey: ['entries', 'calendar', kind, includeHidden, days],
    queryFn: async () => {
      const search = { kind, include_hidden: includeHidden, name: '', ...toLimits(days) };
      const items: Entry[] = [];
      for (;;) {
        const page = await api.searchEntries({ ...search, limit: MAX_PAGE, offset: items.length });
        items.push(...page.items);
        if (page.items.length === 0 || items.length >= page.total) break;
      }
      return items.sort((a, b) => Date.parse(entryDate(a)) - Date.parse(entryDate(b)));
    },
    placeholderData: keepPreviousData,
  });
}

/** Every entry placed on the body, most recent first. */
export function usePlacedEntries() {
  return useQuery({
    queryKey: ['entries', 'placed'],
    queryFn: async () => {
      const lists = await Promise.all(placedKinds.map((kind) => allEntries(kind)));
      return lists
        .flat()
        .filter(isPlaced)
        .sort((a, b) => Date.parse(entryDate(b)) - Date.parse(entryDate(a)));
    },
  });
}

/** The conditions of the user, most recent first. */
export function useConditions(enabled = true) {
  const { data } = useQuery({ ...entriesQuery('condition'), enabled });
  return (data?.items ?? []).filter((entry) => entry.kind === 'condition');
}

/** Names of the conditions an entry is linked to, for those among the ones loaded. */
export function useConditionNames(ids: string[]): string[] {
  const conditions = useConditions(ids.length > 0);
  return ids.flatMap((id) => conditions.find((condition) => condition.id === id)?.name || []);
}

/** Entries feed the timeline, the body view and the metrics: refresh them all. */
export function useRefreshTwin() {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['entries'] }),
      client.invalidateQueries({ queryKey: ['metrics'] }),
    ]);
}

export function useSaveEntry() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: ({ id, entry }: { id?: string; entry: EntryRequest }) =>
      id ? api.updateEntry(id, entry) : api.addEntry(entry),
    onSuccess: refresh,
  });
}

export function useDeleteEntry() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: ({ id, kind }: Pick<Entry, 'id' | 'kind'>) =>
      kind === 'document' ? api.deleteDocument(id) : api.deleteEntry(id),
    onSuccess: refresh,
  });
}

export function useHideAppointment() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: ({ id, hidden }: { id: string; hidden: boolean }) =>
      api.hideAppointment(id, hidden),
    onSuccess: refresh,
  });
}

export function useCorrectAppointment() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: ({
      id,
      ...correction
    }: { id: string } & Parameters<typeof api.correctAppointment>[1]) =>
      api.correctAppointment(id, correction),
    onSuccess: refresh,
  });
}
