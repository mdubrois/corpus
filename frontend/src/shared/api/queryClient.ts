import { QueryClient } from '@tanstack/react-query';

import { ApiError, setCsrfToken, setSignedOutHandler } from './client';

export const sessionKey = ['session'];

/** Forget everything about the user: health data must not outlive the session. */
export function clearUserData(client: QueryClient): void {
  setCsrfToken('');
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== sessionKey[0] });
  client.getMutationCache().clear();
  client.setQueryData(sessionKey, null);
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: true,
      staleTime: 10_000,
      // Retrying only helps when the network or the server failed.
      retry: (count, error) =>
        count < 1 && error instanceof ApiError && (error.status === 0 || error.status >= 500),
    },
  },
});

setSignedOutHandler(() => clearUserData(queryClient));
