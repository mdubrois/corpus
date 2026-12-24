import { Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { DocumentAnswer, DocumentEntry } from '../../shared/api/types';
import { formatList } from '../../shared/i18n/format';

/** What the AI wrote from the documents found, with its sources and the disclaimer. */
export default function SearchAnswer({
  answer,
  documents,
}: {
  answer: NonNullable<DocumentAnswer['answer']>;
  documents: DocumentEntry[];
}) {
  const { t } = useTranslation();
  const names = documents.filter(({ id }) => answer.source_ids.includes(id)).map((d) => d.name);
  return (
    <section
      aria-label={t('documents.ai.answer')}
      className="glass-layer mt-4 space-y-2 rounded-[20px] p-4 text-sm"
    >
      <h3 className="flex items-center gap-2 font-bold">
        <Sparkles size={16} aria-hidden="true" className="text-violet" />
        {t('documents.ai.answer')}
      </h3>
      {answer.urgent && (
        <p role="alert" className="font-bold">
          {t('documents.ai.urgent')}
        </p>
      )}
      <p className="break-words whitespace-pre-line">{answer.text}</p>
      {names.length > 0 && (
        <p className="break-words text-violet">
          {t('documents.ai.sources', { names: formatList(names) })}
        </p>
      )}
      <p className="text-xs text-muted">{t('documents.ai.disclaimer')}</p>
    </section>
  );
}
