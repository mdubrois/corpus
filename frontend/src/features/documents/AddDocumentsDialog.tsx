import { Upload } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import Dialog from '../../shared/ui/Dialog';
import { primary, subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import { useRefreshTwin } from '../entries/useEntries';
import { isImage, toDocuments } from './chosenFiles';
import ReviewFile from './ReviewFile';
import { useCanRead } from './useDocuments';

/** Choose files, then check and save them one document after the other. */
export default function AddDocumentsDialog({
  appointmentIds = [],
  conditionIds = [],
  onClose,
  onSaved,
}: {
  appointmentIds?: string[];
  conditionIds?: string[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const refresh = useRefreshTwin();
  const canRead = useCanRead();
  const [chosen, setChosen] = useState<File[]>([]);
  const [asSequence, setAsSequence] = useState(true);
  const [queue, setQueue] = useState<File[][] | null>(null);
  const [current, setCurrent] = useState(0);
  const files = queue?.[current];

  const next = () => {
    if (queue && current + 1 < queue.length) setCurrent(current + 1);
    else onClose();
  };
  const start = (event: FormEvent) => {
    event.preventDefault();
    if (chosen.length) setQueue(toDocuments(chosen, asSequence));
  };

  if (files && session)
    return (
      <Dialog wide title={t('documents.reviewTitle')} onClose={onClose}>
        {queue.length > 1 && (
          <p className="mb-2 text-sm font-bold text-violet">
            {t('documents.queue', { current: current + 1, total: queue.length })}
          </p>
        )}
        <ReviewFile
          key={current}
          files={files}
          identity={{
            name: session.name,
            email: session.email,
            birthDate: session.birth_date,
          }}
          links={{ appointment_ids: appointmentIds, condition_ids: conditionIds }}
          onSaved={({ id }) => {
            void refresh();
            // Not waited for. Should it fail, the Documents page offers to try again.
            if (canRead)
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

  return (
    <Dialog title={t('documents.add')} onClose={onClose}>
      <form className="space-y-4" onSubmit={start}>
        <p className="text-sm">{t('documents.privacy')}</p>
        <div>
          <label
            className={`${subtle} w-full cursor-pointer focus-within:outline-2 focus-within:outline-violet`}
          >
            <Upload aria-hidden className="size-5" />
            {t('documents.choose')}
            <input
              type="file"
              multiple
              accept="image/*,application/pdf"
              className="sr-only"
              onChange={(event) => setChosen([...(event.target.files ?? [])])}
            />
          </label>
          <p role="status" className="mt-1 text-center text-sm font-bold break-all">
            {chosen.length === 1 && chosen[0]?.name}
            {chosen.length > 1 && t('documents.chosen', { count: chosen.length })}
          </p>
        </div>
        <p className="text-sm text-muted">{t('documents.chooseHint')}</p>
        {chosen.filter(isImage).length > 1 && (
          <fieldset>
            <legend className="text-sm font-bold">{t('documents.grouping')}</legend>
            {[true, false].map((value) => (
              <label key={String(value)} className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="radio"
                  name="grouping"
                  className="accent-violet"
                  checked={asSequence === value}
                  onChange={() => setAsSequence(value)}
                />
                {t(value ? 'documents.asSequence' : 'documents.asSeparate')}
              </label>
            ))}
          </fieldset>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={subtle} onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className={primary} disabled={!chosen.length}>
            {t('documents.start')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
