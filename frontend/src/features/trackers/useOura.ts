import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';

import { api } from '../../shared/api/endpoints';
import { useRefreshTwin } from '../entries/useEntries';

const statusKey = ['tracker', 'oura'];
const syncKey = ['oura-sync'];

export function useOuraStatus(enabled: boolean) {
  return useQuery({ queryKey: statusKey, queryFn: api.oura, enabled });
}

/** Whether a sync is running, wherever it was started. */
export const useIsSyncingOura = () => useIsMutating({ mutationKey: syncKey }) > 0;

/** The one sync of the app. Runs by itself once per visit if Oura is connected.
 * Nothing has to be confirmed first: an account there is of one person. */
export function useOuraSync(enabled: boolean) {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  const status = useOuraStatus(enabled);
  const sync = useMutation({
    mutationKey: syncKey,
    mutationFn: api.syncOura,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
  const { mutate } = sync;
  const connected = status.data?.connected;
  const decided = useRef(false);
  useEffect(() => {
    // Only the first answer counts: connecting later starts its own sync.
    if (decided.current || connected === undefined) return;
    decided.current = true;
    if (connected) mutate();
  }, [connected, mutate]);
  return sync;
}

/** Leaves the app for Oura, which sends the browser back to /oura. */
export function useAuthorizeOura() {
  return useMutation({
    mutationFn: api.authorizeOura,
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export function useDisconnectOura() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.disconnectOura,
    onSuccess: () => client.invalidateQueries({ queryKey: statusKey }),
  });
}

export function useDeleteOuraData() {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  return useMutation({
    mutationFn: api.deleteOuraData,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
}
