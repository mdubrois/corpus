import type { DocumentEntry, MimeType } from '../../shared/api/types';

export type DocumentKind = 'image' | 'sequence' | 'pdf';

export function documentType({
  mime_type: mimeType,
  sizes,
}: Pick<DocumentEntry, 'mime_type' | 'sizes'>): DocumentKind {
  if (mimeType === 'application/pdf') return 'pdf';
  return sizes.length > 1 ? 'sequence' : 'image';
}

export const extensions: Record<MimeType, string> = {
  'image/jpeg': 'jpg',
  'image/png': 'png',
  'application/pdf': 'pdf',
};
