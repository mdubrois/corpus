import { TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { Analysis, Entry } from '../../shared/api/types';
import { formatDate } from '../../shared/i18n/format';
import { formatEntryDate } from '../entries/entryDate';
import { useEntryText } from '../entries/useEntryText';

/** One answer of the agent, always with its sources, its doubts and the disclaimer. */
export default function AnalysisView({
  analysis,
  entries,
}: {
  analysis: Analysis;
  entries: Entry[];
}) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const questions = analysis.is_sample ? [t('agent.sampleQuestion')] : analysis.questions;

  const sourceTitle = (id: string) => {
    const entry = entries.find((candidate) => candidate.id === id);
    if (!entry) return t('agent.deletedSource');
    return `${entryText(entry).title} (${formatEntryDate(entry)})`;
  };

  return (
    <article className="glass-layer glass-enter my-4 space-y-3 rounded-[20px] p-4 text-sm">
      <h3 className="font-bold">
        {t('agent.history', {
          date: formatDate(analysis.date_time, { dateStyle: 'long', timeStyle: 'short' }),
        })}
      </h3>
      {analysis.name && <p className="font-bold">{analysis.name}</p>}
      {analysis.urgent && (
        <div role="alert" className="rounded-xl border-2 border-(--chart-heart) p-3">
          <p className="flex items-center gap-2 font-bold">
            <TriangleAlert size={17} aria-hidden="true" />
            {t('agent.urgent')}
          </p>
          <p className="mt-1">{analysis.urgent_reason}</p>
          <p className="mt-1 font-bold">{t('agent.urgentHelp')}</p>
        </div>
      )}
      <p className="whitespace-pre-line">
        {analysis.is_sample ? t('agent.sampleText') : analysis.description}
      </p>
      {analysis.findings.length > 0 && (
        <div className="space-y-3">
          <h4 className="font-bold text-violet">{t('agent.findings')}</h4>
          {analysis.findings.map((finding) => (
            <div key={finding.title}>
              <p className="font-bold">{finding.title}</p>
              <p>{finding.explanation}</p>
              {finding.uncertainty && (
                <p className="text-muted">
                  {t('agent.uncertainty', { text: finding.uncertainty })}
                </p>
              )}
              {finding.evidence.length > 0 && (
                <p className="text-muted">
                  {t('agent.sources', {
                    count: finding.evidence.length,
                    titles: finding.evidence.map(sourceTitle).join(', '),
                  })}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
      {questions.length > 0 && (
        <div>
          <h4 className="font-bold text-violet">{t('agent.questions')}</h4>
          <ul className="mt-1 list-disc space-y-1 ps-5">
            {questions.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-muted">{t('agent.disclaimer')}</p>
    </article>
  );
}
