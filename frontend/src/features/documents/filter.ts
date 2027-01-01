import type { DocumentEntry, MimeType } from '../../shared/api/types';
import { toLocalInput } from '../../shared/i18n/format';
import type { Range } from '../../shared/period/period';

export interface DocumentFilter {
  name: string;
  /** Days it was added, both included. */
  range: Range;
  conditionId: string | null;
  appointmentId: string | null;
  mimeType: MimeType | null;
}

/** Lower case without accents: "echographie" finds "Échographie". */
const fold = (text: string) => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();

/** The documents that match every filter in use. */
export function filterDocuments(
  documents: DocumentEntry[],
  filter: DocumentFilter,
  /** Those found by the search in the content. */
  inContent?: ReadonlyMap<string, unknown>,
) {
  const { range, conditionId, appointmentId, mimeType } = filter;
  const name = fold(filter.name.trim());
  return documents.filter((document) => {
    const day = document.created_at ? toLocalInput(document.created_at).slice(0, 10) : '';
    return (
      (fold(document.name).includes(name) || !!inContent?.has(document.id)) &&
      (!range.from || day >= range.from) &&
      (!range.to || day <= range.to) &&
      (!conditionId || document.condition_ids.includes(conditionId)) &&
      (!appointmentId || document.appointment_ids.includes(appointmentId)) &&
      (!mimeType || document.mime_type === mimeType)
    );
  });
}
