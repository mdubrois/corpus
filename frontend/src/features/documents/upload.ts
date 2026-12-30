import { api } from '../../shared/api/endpoints';
import type { DocumentEntry, DocumentRequest, DocumentUpdate } from '../../shared/api/types';
import { fileError } from './anonymize/source';

/** Same as PART_BYTES in the backend, which refuses any other size. */
export const PART_BYTES = 4 * 1024 * 1024;
/** Same as MAX_DOCUMENT_BYTES in the backend. */
const MAX_DOCUMENT_BYTES = 200 * 1024 * 1024;
const AT_ONCE = 3;

/** Run a task for each number below `count`, a few at a time. Stops at the first error. */
async function each(count: number, task: (number: number) => Promise<void>): Promise<void> {
  let next = 0;
  const run = async () => {
    while (next < count) {
      try {
        await task(next++);
      } catch (error) {
        next = count;
        throw error;
      }
    }
  };
  await Promise.all(Array.from({ length: Math.min(AT_ONCE, count) }, run));
}

/** Send an anonymised document. Without text, it is never read by the AI. It only appears in the lists once it is complete. */
export async function uploadDocument(
  details: DocumentUpdate,
  mimeType: DocumentRequest['mime_type'],
  files: Blob[],
  onProgress: (done: number) => void,
  signal: AbortSignal,
  hasText = true,
): Promise<DocumentEntry> {
  const content = new Blob(files); // one after the other, `sizes` tells them apart
  if (content.size > MAX_DOCUMENT_BYTES) throw fileError('document_too_large');
  signal.throwIfAborted();
  const { id } = await api.startDocument({
    ...details,
    mime_type: mimeType,
    sizes: files.map((file) => file.size),
    has_text: hasText,
  });
  try {
    const parts = Math.ceil(content.size / PART_BYTES);
    let done = 0;
    await each(parts, async (number) => {
      signal.throwIfAborted();
      const start = number * PART_BYTES;
      await api.putDocumentPart(id, number, content.slice(start, start + PART_BYTES));
      onProgress(++done / parts);
    });
    signal.throwIfAborted();
    return await api.finishDocument(id);
  } catch (error) {
    // Should this fail too, the backend deletes it after a day.
    await api.deleteDocument(id).catch(() => {});
    throw error;
  }
}

/** The files of a document. */
export async function downloadDocument(document: DocumentEntry): Promise<Blob[]> {
  const total = document.sizes.reduce((sum, size) => sum + size, 0);
  const parts: Blob[] = [];
  await each(Math.ceil(total / PART_BYTES), async (number) => {
    parts[number] = await api.documentPart(document.id, number);
  });
  const content = new Blob(parts);
  let start = 0;
  return document.sizes.map((size) => content.slice(start, (start += size), document.mime_type));
}
