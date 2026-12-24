import { LoaderCircle, Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry } from '../../shared/api/types';
import { formatList } from '../../shared/i18n/format';
import AnswerText from './AnswerText';
import type { WrittenAnswer } from './useDocuments';

/** What is being done for an AI search. */
export function SearchProgress({ step }: { step: string }) {
  return (
    <p role="status" className="mt-3 flex items-center gap-2 text-sm text-muted">
      <LoaderCircle size={16} aria-hidden="true" className="text-violet motion-safe:animate-spin" />
      {step}
    </p>
  );
}

/** What the AI writes from the documents found, with its sources and the disclaimer. */
export default function SearchAnswer({
  answer,
  documents,
}: {
  answer: WrittenAnswer;
  documents: DocumentEntry[];
}) {
  const { t } = useTranslation();
  const names = documents.filter(({ id }) => answer.sourceIds.includes(id)).map((d) => d.name);
  return (
    <section
      aria-label={t('documents.ai.answer')}
      aria-busy={!answer.done}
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
      <AnswerText text={answer.text} />
      {names.length > 0 && (
        <p className="break-words text-violet">
          {t('documents.ai.sources', { names: formatList(names) })}
        </p>
      )}
      <p className="text-xs text-muted">{t('documents.ai.disclaimer')}</p>
    </section>
  );
}
