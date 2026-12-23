import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';

import { api } from '../../shared/api/endpoints';
import { useRefreshTwin } from '../entries/useEntries';

const statusKey = ['tracker', 'garmin'];
const syncKey = ['garmin-sync'];

export function useGarminStatus(enabled: boolean) {
  return useQuery({ queryKey: statusKey, queryFn: api.garmin, enabled });
}

/** Whether a sync is running, wherever it was started. */
export const useIsSyncing = () => useIsMutating({ mutationKey: syncKey }) > 0;

/** The one sync of the app. Runs by itself once per visit if Garmin is connected. It never
 * blocks the pages: they show what is stored, then refresh. */
export function useGarminSync(enabled: boolean) {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  const status = useGarminStatus(enabled);
  const sync = useMutation({
    mutationKey: syncKey,
    mutationFn: api.syncGarmin,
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

export function useConnectGarmin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.connectGarmin,
    gcTime: 0, // the key must not stay in memory
    onSuccess: () => client.invalidateQueries({ queryKey: statusKey }),
  });
}

export function useDisconnectGarmin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.disconnectGarmin,
    onSuccess: () => client.invalidateQueries({ queryKey: statusKey }),
  });
}
