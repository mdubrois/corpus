import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';

import { api } from '../../shared/api/endpoints';
import { useRefreshTwin } from '../entries/useEntries';

const statusKey = ['tracker', 'withings'];
const syncKey = ['withings-sync'];

export function useWithingsStatus(enabled: boolean) {
  return useQuery({ queryKey: statusKey, queryFn: api.withings, enabled });
}

/** Whether a sync is running, wherever it was started. */
export const useIsSyncingWithings = () => useIsMutating({ mutationKey: syncKey }) > 0;

/** The one sync of the app. Runs by itself once per visit if Withings is connected and the
 * user confirmed that the data is theirs. */
export function useWithingsSync(enabled: boolean) {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  const status = useWithingsStatus(enabled);
  const sync = useMutation({
    mutationKey: syncKey,
    mutationFn: api.syncWithings,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
  const { mutate } = sync;
  const ready = status.data && status.data.connected && !status.data.needs_confirmation;
  const decided = useRef(false);
  useEffect(() => {
    // Only the first answer counts: confirming later starts its own sync.
    if (decided.current || ready === undefined) return;
    decided.current = true;
    if (ready) mutate();
  }, [ready, mutate]);
  return sync;
}

/** Leaves the app for Withings, which sends the browser back to /withings. */
export function useAuthorizeWithings() {
  return useMutation({
    mutationFn: api.authorizeWithings,
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export function useConfirmWithings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.confirmWithings,
    onSuccess: (status) => client.setQueryData(statusKey, status),
  });
}

export function useDisconnectWithings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.disconnectWithings,
    onSuccess: () => client.invalidateQueries({ queryKey: statusKey }),
  });
}

export function useDeleteWithingsData() {
  const client = useQueryClient();
  const refreshTwin = useRefreshTwin();
  return useMutation({
    mutationFn: api.deleteWithingsData,
    onSuccess: () =>
      Promise.all([refreshTwin(), client.invalidateQueries({ queryKey: statusKey })]),
  });
}
