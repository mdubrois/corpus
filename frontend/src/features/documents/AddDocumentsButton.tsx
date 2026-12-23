import { FilePlus2 } from 'lucide-react';
import { lazy, Suspense, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import { useShell } from '../layout/shellContext';

// Text recognition and the readers are heavy: only loaded by those who add a document.
const AddDocumentsDialog = lazy(() => import('./AddDocumentsDialog'));

/** Starts new documents, linked at once to the given entries. */
export default function AddDocumentsButton(links: {
  appointmentIds?: string[];
  conditionIds?: string[];
}) {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const { notify } = useShell();
  const [open, setOpen] = useState(false);
  if (!session?.documents_enabled)
    return <p className="text-sm text-muted">{t('documents.off')}</p>;
  return (
    <>
      <button type="button" className={subtle} aria-haspopup="dialog" onClick={() => setOpen(true)}>
        <FilePlus2 size={16} aria-hidden="true" />
        {t('documents.add')}
      </button>
      {open && (
        <Suspense>
          <AddDocumentsDialog {...links} onClose={() => setOpen(false)} onSaved={notify} />
        </Suspense>
      )}
    </>
  );
}
