import { beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../../shared/api/client';
import { api } from '../../shared/api/endpoints';
import type { DocumentEntry } from '../../shared/api/types';
import { toDocuments } from './chosenFiles';
import { downloadDocument, PART_BYTES, uploadDocument } from './upload';

vi.mock('../../shared/api/endpoints', () => ({
  api: {
    startDocument: vi.fn(),
    putDocumentPart: vi.fn(),
    finishDocument: vi.fn(),
    deleteDocument: vi.fn(),
    documentPart: vi.fn(),
  },
}));
const mocked = vi.mocked(api);
const document = { id: 'd1', mime_type: 'image/png', sizes: [3, 2] } as DocumentEntry;
const details = { name: 'IRM', description: '', appointment_ids: ['a1'], condition_ids: [] };
const signal = new AbortController().signal;

beforeEach(() => {
  vi.resetAllMocks();
  mocked.startDocument.mockResolvedValue(document);
  mocked.finishDocument.mockResolvedValue(document);
  mocked.deleteDocument.mockResolvedValue(undefined);
});

describe('uploadDocument', () => {
  const files = [new Blob([new Uint8Array(PART_BYTES)]), new Blob(['abc'])];

  it('sends the files as one content, cut into parts', async () => {
    await uploadDocument(details, 'image/png', files, () => {}, signal);
    expect(mocked.startDocument).toHaveBeenCalledWith({
      ...details,
      mime_type: 'image/png',
      sizes: [PART_BYTES, 3],
      has_text: true,
    });
    const sent = mocked.putDocumentPart.mock.calls.map(([, number, part]) => [number, part.size]);
    expect(sent).toEqual([
      [0, PART_BYTES],
      [1, 3],
    ]);
    expect(mocked.finishDocument).toHaveBeenCalledWith('d1');
  });

  it('leaves nothing behind when a part is refused', async () => {
    mocked.putDocumentPart.mockRejectedValue(new ApiError(422, 'document_not_anonymized'));
    await expect(
      uploadDocument(details, 'image/png', files, () => {}, signal),
    ).rejects.toMatchObject({ code: 'document_not_anonymized' });
    expect(mocked.finishDocument).not.toHaveBeenCalled();
    expect(mocked.deleteDocument).toHaveBeenCalledWith('d1');
  });

  it('sends nothing once cancelled', async () => {
    const cancelled = AbortSignal.abort();
    await expect(
      uploadDocument(details, 'image/png', files, () => {}, cancelled),
    ).rejects.toThrow();
    expect(mocked.startDocument).not.toHaveBeenCalled();
  });
});

it('cuts parts of the size that the backend expects', () => {
  // PART_BYTES in backend/app/domain/records.py: any other size is refused.
  expect(PART_BYTES).toBe(4_194_304);
});

it('gives back each file of a document', async () => {
  mocked.documentPart.mockResolvedValue(new Blob(['abcde']));
  const files = await downloadDocument(document);
  expect(await Promise.all(files.map((file) => file.text()))).toEqual(['abc', 'de']);
  expect(files[0]!.type).toBe('image/png');
});

it('groups the images in the order of their numbers', () => {
  const file = (name: string, type = 'image/png') => new File([], name, { type });
  const chosen = [file('s10.png'), file('r.pdf', 'application/pdf'), file('s2.png')];
  const names = (asSequence: boolean) =>
    toDocuments(chosen, asSequence).map((files) => files.map(({ name }) => name));
  expect(names(true)).toEqual([['s2.png', 's10.png'], ['r.pdf']]);
  expect(names(false)).toEqual([['r.pdf'], ['s2.png'], ['s10.png']]);
});
