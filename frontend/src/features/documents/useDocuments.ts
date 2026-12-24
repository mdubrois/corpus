import { useMutation, useQuery } from '@tanstack/react-query';

import { api } from '../../shared/api/endpoints';
import type { DocumentEntry, DocumentSearch, DocumentUpdate } from '../../shared/api/types';
import { useSession } from '../auth/useSession';
import { allEntries, useRefreshTwin } from '../entries/useEntries';
import { downloadDocument } from './upload';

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

/** The answer of the AI, asked once the documents are found and shown. */
export function useDocumentAnswer(query: string, found: DocumentSearch['items'] | undefined) {
  const sources = (found ?? [])
    .slice(0, 20)
    .map(({ document_id, positions }) => ({ document_id, positions }));
  return useQuery({
    queryKey: ['entries', 'document-answer', query, sources],
    queryFn: async () => (await api.answerFromDocuments({ query, sources })).answer,
    enabled: sources.length > 0,
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
}
