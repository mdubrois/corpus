import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry, DocumentUpdate } from '../../shared/api/types';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import DocumentFields from './DocumentFields';
import { useUpdateDocument } from './useDocuments';

/** Corrects what describes a document. Its content cannot change. */
export default function EditDocumentDialog({
  document,
  onClose,
  onSaved,
}: {
  document: DocumentEntry;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const save = useUpdateDocument();
  const [details, setDetails] = useState<DocumentUpdate>({
    name: document.name,
    description: document.description,
    appointment_ids: document.appointment_ids,
    condition_ids: document.condition_ids,
  });
  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(
      { id: document.id, ...details },
      {
        onSuccess: () => {
          onSaved();
          onClose();
        },
      },
    );
  };
  return (
    <Dialog title={t('documents.editTitle')} onClose={onClose}>
      <form className="space-y-4" onSubmit={onSubmit}>
        <DocumentFields value={details} onChange={setDetails} />
        <FormError error={save.error} />
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={subtle} onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className={primary} disabled={save.isPending}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
