import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from '../../shared/api/endpoints';
import { sessionKey } from '../../shared/api/queryClient';
import type { Currency } from '../../shared/api/types';

const aiKey = ['ai'];

export const useAiSettings = () => useQuery({ queryKey: [...aiKey, 'settings'], queryFn: api.ai });

/** What was used this month. Read again each time it is shown: it changes elsewhere. */
export const useAiUsage = (currency: Currency) =>
  useQuery({ queryKey: [...aiKey, 'usage', currency], queryFn: api.aiUsage, staleTime: 0 });

/** The session tells whether there is a key: the pages show the AI from it. */
function useRefreshAi() {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: aiKey }),
      client.invalidateQueries({ queryKey: sessionKey }),
    ]);
}

export function useSaveAiKey() {
  const refresh = useRefreshAi();
  return useMutation({
    mutationFn: api.saveAiKey,
    gcTime: 0, // the key must not stay in memory
    onSuccess: refresh,
  });
}

export function useDeleteAiKey() {
  const refresh = useRefreshAi();
  return useMutation({ mutationFn: api.deleteAiKey, onSuccess: refresh });
}

export function useSaveAiLimit() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.saveAiLimit,
    onSuccess: () => client.invalidateQueries({ queryKey: aiKey }),
  });
}
