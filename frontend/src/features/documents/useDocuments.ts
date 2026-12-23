import { useMutation, useQuery } from '@tanstack/react-query';

import { api } from '../../shared/api/endpoints';
import type { DocumentEntry, DocumentUpdate } from '../../shared/api/types';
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

/** Ids of the documents with all these words in their name or in their content. The
 * search is done by the server: the content stays there. */
export function useContentSearch(words: string) {
  return useQuery({
    queryKey: ['entries', 'document-search', words],
    queryFn: async () => {
      const ids = new Set<string>();
      for (let offset = 0; ; offset += 100) {
        const page = await api.searchEntries({
          kind: 'document',
          name: words,
          limit: 100,
          offset,
          include_hidden: false,
        });
        page.items.forEach(({ id }) => ids.add(id));
        if (page.items.length === 0 || ids.size >= page.total) return ids;
      }
    },
    enabled: words !== '',
    gcTime: 0, // what was searched is not kept
  });
}
