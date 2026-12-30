import { useTranslation } from 'react-i18next';

import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { panel, subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import AiKeyNotice from '../ai/AiKeyNotice';
import ConsentCard from '../consent/ConsentCard';
import AddDocumentsButton from './AddDocumentsButton';
import DocumentList from './DocumentList';
import { useCanRead, useDocuments, useReadDocuments } from './useDocuments';

export default function DocumentsPage() {
  const { t } = useTranslation();
  const documents = useDocuments();
  const canRead = useCanRead();
  const { data: session } = useSession();
  // An AI is set up, but was not agreed to: say why the content cannot be searched.
  const needsConsent = session?.agent === 'claude' && !session.consents.ai_analysis;
  const read = useReadDocuments();
  const unread = (documents.data ?? []).filter((item) => !item.text_read).map(({ id }) => id);
  return (
    <section className={`${panel} p-5 sm:p-6`} aria-label={t('nav.documents')}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 basis-72 text-sm text-muted">
          <p>{t('documents.intro')}</p>
          <p>{t('documents.privacy')}</p>
        </div>
        <AddDocumentsButton />
      </div>
      {canRead && unread.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <p>{t('documents.unread', { count: unread.length })}</p>
          <button
            type="button"
            className={subtle}
            disabled={read.isPending}
            onClick={() => read.mutate(unread)}
          >
            {t(read.isPending ? 'documents.reading' : 'documents.read')}
          </button>
        </div>
      )}
      {needsConsent && unread.length > 0 && (
        <div className="mt-3 max-w-2xl space-y-2 text-sm">
          <p className="font-bold">{t('documents.unread', { count: unread.length })}</p>
          <ConsentCard purpose="ai_analysis" granted={false} />
        </div>
      )}
      {session && session.agent !== 'claude' && unread.length > 0 && <AiKeyNotice />}
      <FormError error={read.error} />
      {documents.isPending && <Loading />}
      {documents.isError && (
        <LoadError error={documents.error} onRetry={() => void documents.refetch()} />
      )}
      {documents.data &&
        (documents.data.length ? (
          <DocumentList documents={documents.data} />
        ) : (
          <p className="mt-3 py-4 text-sm text-muted">{t('documents.empty')}</p>
        ))}
    </section>
  );
}
