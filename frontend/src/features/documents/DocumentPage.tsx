import { ArrowLeft } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { Entry } from '../../shared/api/types';
import { LoadError, Loading } from '../../shared/ui/States';
import { panel, textAction } from '../../shared/ui/styles';
import EntryDetails, { EntryContent } from '../timeline/EntryDetails';
import { useDocuments } from './useDocuments';

/** One document on its own page, so that several can be open in as many tabs. */
export default function DocumentPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const documents = useDocuments();
  const [followed, setFollowed] = useState<Entry | null>(null);
  const document = documents.data?.find((item) => item.id === id);

  return (
    <section className={`${panel} p-5 sm:p-6`} aria-label={document?.name ?? t('nav.documents')}>
      <Link to="/documents" className={textAction}>
        <ArrowLeft size={16} aria-hidden="true" />
        {t('documents.all')}
      </Link>
      {documents.isPending && <Loading />}
      {documents.isError && (
        <LoadError error={documents.error} onRetry={() => void documents.refetch()} />
      )}
      {documents.data && !document && (
        <p className="py-4 text-sm text-muted">{t('documents.notFound')}</p>
      )}
      {document && (
        <>
          <h2 className="font-display text-xl font-extrabold break-words">{document.name}</h2>
          <EntryContent entry={document} onFollow={setFollowed} />
        </>
      )}
      {followed && <EntryDetails entry={followed} onClose={() => setFollowed(null)} />}
    </section>
  );
}
