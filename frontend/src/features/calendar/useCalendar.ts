import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';

import { api } from '../../shared/api/endpoints';
import { useRefreshTwin } from '../entries/useEntries';

const statusKey = ['calendar'];
const syncKey = ['calendar-sync'];

export function useCalendarStatus(enabled: boolean) {
  return useQuery({ queryKey: statusKey, queryFn: api.calendar, enabled });
}

/** Whether an import is running, wherever it was started. */
export const useIsImporting = () => useIsMutating({ mutationKey: syncKey }) > 0;

/** The one import of the app. Runs by itself once per visit if a calendar is connected,
 * which includes the return from Google. */
export function useCalendarSync(enabled: boolean) {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  const status = useCalendarStatus(enabled);
  const sync = useMutation({
    mutationKey: syncKey,
    mutationFn: api.syncCalendar,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
  const { mutate } = sync;
  // Without the AI consent, the settings can still have loaded the status.
  const connected = enabled ? status.data?.connected : undefined;
  const decided = useRef(false);
  useEffect(() => {
    if (decided.current || connected === undefined) return;
    decided.current = true;
    if (connected) mutate();
  }, [connected, mutate]);
  return sync;
}

/** Leaves the app for Google, which sends the browser back to /google-calendar. */
export function useAuthorizeCalendar() {
  return useMutation({
    mutationFn: api.authorizeCalendar,
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export function useDisconnectCalendar() {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin(); // the links to Google Calendar go away
  return useMutation({
    mutationFn: api.disconnectCalendar,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
}
