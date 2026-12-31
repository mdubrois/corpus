import { LoaderCircle, Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry } from '../../shared/api/types';
import { formatListParts } from '../../shared/i18n/format';
import CopyButton from '../../shared/ui/CopyButton';
import AnswerText from './AnswerText';
import DocumentLink from './DocumentLink';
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
  const sources = documents.filter(({ id }) => answer.sourceIds.includes(id));
  // The names are links: put them where the translation puts them.
  const [before, after] = t('documents.ai.sources', { names: '\u0000' }).split('\u0000');
  return (
    <section
      aria-label={t('documents.ai.answer')}
      aria-busy={!answer.done}
      className="glass-layer mt-4 space-y-2 rounded-[20px] p-4 text-sm"
    >
      <h3 className="flex items-center gap-2 font-bold">
        <Sparkles size={16} aria-hidden="true" className="text-violet" />
        {t('documents.ai.answer')}
        {/* As Markdown, to keep its headings and bullets, with its disclaimer, which must
            follow it wherever it goes. */}
        {answer.done && (
          <CopyButton
            key={answer.text}
            text={`${answer.text.trim()}\n\n${t('documents.ai.disclaimer')}`}
            className="ms-auto"
          />
        )}
      </h3>
      {answer.urgent && (
        <p role="alert" className="font-bold">
          {t('documents.ai.urgent')}
        </p>
      )}
      <AnswerText text={answer.text} />
      {sources.length > 0 && (
        <p className="break-words text-violet">
          {before}
          {formatListParts(sources.map((d) => d.name)).map((part, n) =>
            part.index === null ? (
              part.value
            ) : (
              <DocumentLink key={n} document={sources[part.index]!} />
            ),
          )}
          {after}
        </p>
      )}
      <p className="text-xs text-muted">{t('documents.ai.disclaimer')}</p>
    </section>
  );
}
