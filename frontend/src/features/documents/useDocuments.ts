import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type {
  AnswerLine,
  DocumentEntry,
  DocumentSearch,
  DocumentUpdate,
  Session,
} from '../../shared/api/types';
import { useSession } from '../auth/useSession';
import { allEntries, useRefreshTwin } from '../entries/useEntries';
import type { Identity } from './anonymize/identity';
import { downloadDocument } from './upload';

/** What the account says about the user, to find and hide it. */
export const identityOf = (session: Session): Identity => ({
  name: session.name,
  email: session.email,
  birthDate: session.birth_date,
});

/** Every document, most recent first. */
export function useDocuments() {
  return useQuery({
    queryKey: ['entries', 'documents'],
    queryFn: async () =>
      (await allEntries('document')).filter((entry) => entry.kind === 'document'),
  });
}

/** The content of a document. Forgotten as soon as it is closed. */
export function useDocumentFiles(document: DocumentEntry) {
  return useQuery({
    queryKey: ['document-files', document.id],
    queryFn: () => downloadDocument(document),
    staleTime: Infinity, // it never changes
    gcTime: 0,
  });
}

export function useUpdateDocument() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: ({ id, ...details }: { id: string } & DocumentUpdate) =>
      api.updateDocument(id, details),
    onSuccess: refresh,
  });
}

/** Whether documents can be read: an AI is set up, and the user agreed to it. */
export function useCanRead() {
  const { data: session } = useSession();
  return session?.agent === 'claude' && session.consents.ai_analysis;
}

/** Read documents one after the other. Stops at the first error. */
export function useReadDocuments() {
  const refresh = useRefreshTwin();
  return useMutation({
    mutationFn: async (ids: string[]) => {
      for (const id of ids) await api.readDocument(id);
    },
    onSettled: refresh,
  });
}

/** Searched by the server, where the content stays. Without the AI, by the words of
 * the name or content; with it, also by meaning. Null scope: every document. */
export function useDocumentSearch(query: string, ai: boolean, scope: string[] | null) {
  return useQuery({
    queryKey: ['entries', 'document-search', query, ai, scope],
    queryFn: () => api.searchDocuments({ query, ai, document_ids: scope }),
    enabled: query !== '',
    gcTime: 0, // what was searched is not kept
    // Each search with the AI costs requests to it: only when asked.
    staleTime: Infinity,
    retry: false,
  });
}

export interface WrittenAnswer {
  /** How many documents it is written from. */
  documents: number;
  text: string;
  urgent: boolean;
  sourceIds: string[];
  done: boolean;
}

/** The answer of the AI, asked once the documents are found and shown. ``data`` grows
 * while it is written; null: none of the documents has a text. */
export function useDocumentAnswer(query: string, found: DocumentSearch['items'] | undefined) {
  const client = useQueryClient();
  const sources = (found ?? [])
    .slice(0, 20)
    .map(({ document_id, positions }) => ({ document_id, positions }));
  return useQuery({
    queryKey: ['entries', 'document-answer', query, sources],
    queryFn: async ({ queryKey, signal }): Promise<WrittenAnswer | null> => {
      let answer: WrittenAnswer | null = null;
      let failure: string | null = null;
      const onLine = (line: AnswerLine) => {
        if (line.type === 'error') failure = line.code ?? 'unknown';
        else if (line.type === 'start') {
          if (line.documents > 0) {
            const { documents } = line;
            answer = { documents, text: '', urgent: false, sourceIds: [], done: false };
          }
        } else if (answer) {
          if (line.type === 'urgent') answer = { ...answer, urgent: true };
          else if (line.type === 'text') answer = { ...answer, text: answer.text + line.text };
          else {
            const { source_ids: sourceIds, urgent } = line;
            answer = { ...answer, sourceIds, urgent, done: true };
          }
        }
        client.setQueryData(queryKey, answer);
      };
      await api.answerFromDocuments({ query, sources }, onLine, signal);
      if (failure) throw new ApiError(200, failure);
      // Cut before the end: what was received is not a whole answer.
      const whole = answer as WrittenAnswer | null;
      if (whole && !whole.done) throw new ApiError(0, 'network_error');
      return whole;
    },
    enabled: sources.length > 0,
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
}
