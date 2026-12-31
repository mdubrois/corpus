import {
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query';

import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { Investigation, ProgressLine } from '../../shared/api/types';
import { applyLine } from './progress';

const listKey = ['investigations', 'list'];
const keyOf = (id: string) => ['investigations', 'one', id];
const answerKey = ['answer-investigation'];

/** The last changed first. */
export const useInvestigations = () => useQuery({ queryKey: listKey, queryFn: api.investigations });

export function useInvestigation(id: string) {
  return useQuery({
    queryKey: keyOf(id),
    queryFn: () => api.investigation(id),
    // Only this page changes it. Read again while the agent works, it would lose what the
    // agent has told so far.
    staleTime: Infinity,
  });
}

async function answer(client: QueryClient, id: string): Promise<void> {
  let failure: string | null = null;
  let done = false;
  await api.answerInvestigation(id, (line: ProgressLine) => {
    if (line.type === 'error') failure = line.code;
    if (line.type === 'done') done = true;
    // Nothing is written once the user is signed out: it was forgotten.
    client.setQueryData<Investigation>(keyOf(id), (current) => current && applyLine(current, line));
  });
  if (failure) throw new ApiError(200, failure);
  if (!done) throw new ApiError(0, 'network_error'); // cut before the end
}

/** Ask the agent for the answers that are missing. It goes on when the page is left. */
export function useAnswer() {
  const client = useQueryClient();
  return useMutation({
    mutationKey: answerKey,
    mutationFn: (id: string) => answer(client, id),
    // What was told but not saved is not an answer.
    onError: (_, id) => client.invalidateQueries({ queryKey: keyOf(id) }),
    onSettled: () => client.invalidateQueries({ queryKey: listKey }),
  });
}

/** Whether the agent is working on a discussion, and why it failed if it did. */
export function useAnswerState(id: string): { running: boolean; error: unknown } {
  const states = useMutationState({
    filters: { mutationKey: answerKey, predicate: ({ state }) => state.variables === id },
    select: ({ state }) => state,
  });
  const last = states.at(-1);
  return { running: last?.status === 'pending', error: last?.error ?? null };
}

/** Change a discussion, then ask the agent for the answers. */
function useAsking<Variables>(change: (variables: Variables) => Promise<Investigation>) {
  const client = useQueryClient();
  const { mutate } = useAnswer();
  return useMutation({
    mutationFn: change,
    onSuccess: (investigation) => {
      client.setQueryData(keyOf(investigation.id), investigation);
      mutate(investigation.id);
    },
  });
}

export const useStart = () =>
  useAsking(({ entryId, question }: { entryId: string; question: string }) =>
    api.startInvestigation(entryId, question),
  );

export const useExplore = (id: string) =>
  useAsking(({ turnId, options }: { turnId: string; options: number[] }) =>
    api.exploreOptions(id, turnId, options),
  );

export const useAsk = (id: string) =>
  useAsking(({ turnId, question }: { turnId: string; question: string }) =>
    api.askQuestion(id, turnId, question),
  );

export const useMerge = (id: string) =>
  useAsking(({ turnId, into }: { turnId: string; into: string[] }) =>
    api.mergeBranch(id, turnId, into),
  );

/** A note proposed from a branch: saved only once the user has checked it. */
export const useNoteDraft = (id: string) =>
  useMutation({ mutationFn: (turnId: string) => api.draftNote(id, turnId) });

export function useDeleteInvestigation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteEntry(id),
    onSuccess: (_, id) => {
      client.removeQueries({ queryKey: keyOf(id) });
      // Its notes lose their link to it.
      void client.invalidateQueries({ queryKey: ['entries'] });
      return client.invalidateQueries({ queryKey: listKey });
    },
  });
}
