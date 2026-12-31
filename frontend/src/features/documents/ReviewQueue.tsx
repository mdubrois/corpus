import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { DocumentUpdate } from '../../shared/api/types';
import Dialog from '../../shared/ui/Dialog';
import { useRefreshTwin } from '../entries/useEntries';
import ReviewFile, { type Draft } from './ReviewFile';
import { useCanRead } from './useDocuments';

/** Check and save documents one after the other. */
export default function ReviewQueue({
  drafts,
  links,
  onClose,
  onSaved,
}: {
  drafts: Draft[];
  links: Pick<DocumentUpdate, 'appointment_ids' | 'condition_ids'>;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshTwin();
  const canRead = useCanRead();
  const [current, setCurrent] = useState(0);
  const draft = drafts[current];
  if (!draft) return null;
  const next = () => (current + 1 < drafts.length ? setCurrent(current + 1) : onClose());
  return (
    <Dialog wide title={t('documents.reviewTitle')} onClose={onClose}>
      {drafts.length > 1 && (
        <p className="mb-2 text-sm font-bold text-violet">
          {t('documents.queue', { current: current + 1, total: drafts.length })}
        </p>
      )}
      <ReviewFile
        key={current}
        draft={draft}
        links={links}
        onSaved={({ id }) => {
          void refresh();
          // Not waited for. Should it fail, the Documents page offers to try again.
          if (canRead && draft.hasText)
            void api
              .readDocument(id)
              .then(refresh)
              .catch(() => {});
          onSaved(t('documents.added'));
          next();
        }}
        onSkip={next}
      />
    </Dialog>
  );
}
