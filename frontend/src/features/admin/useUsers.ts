import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';

import { api } from '../../shared/api/endpoints';
import type { User } from '../../shared/api/types';

const PAGE = 20;
const usersKey = ['users'];

/** What to search to find someone: two users can have the same name. */
export const searchFor = ({ name, email }: Pick<User, 'name' | 'email'>) => email ?? name;

/** Every account, last signed in first, a page at a time. */
export function useUsers() {
  return useInfiniteQuery({
    queryKey: usersKey,
    queryFn: ({ pageParam }) => api.users(PAGE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((count, page) => count + page.items.length, 0);
      return last.items.length > 0 && loaded < last.total ? loaded : undefined;
    },
    placeholderData: keepPreviousData,
    // Each page measures the data of its users: not again each time the window is shown.
    refetchOnWindowFocus: false,
  });
}

export function useDeleteUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteUser,
    onSuccess: () => client.invalidateQueries({ queryKey: usersKey }),
  });
}
