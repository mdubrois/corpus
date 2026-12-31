import { BookOpen, Brain, Globe, LoaderCircle, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Entry, Metric, Source, Step } from '../../shared/api/types';
import { useDocuments } from '../documents/useDocuments';
import { useAllEntries } from '../entries/useEntries';
import EntryDetails from '../timeline/EntryDetails';

const icons: Record<Step['kind'], LucideIcon> = { thought: Brain, read: BookOpen, search: Globe };
const tools = [
  'read_entry',
  'list_entries',
  'read_metrics',
  'search_documents',
  'read_document',
  'view_document',
] as const;
type Tool = (typeof tools)[number];
/** More than this is counted, not named. */
const SHOWN = 6;

/** What the agent thought and read. All of it is shown while it works; then only what it
 * read, and the rest on request. */
export default function Reasoning({ steps, live }: { steps: Step[]; live: boolean }) {
  const { t } = useTranslation();
  if (live)
    return (
      <>
        <StepList steps={steps} />
        <p role="status" className="mt-2 flex items-center gap-2 text-muted">
          <LoaderCircle
            size={16}
            aria-hidden="true"
            className="text-violet motion-safe:animate-spin"
          />
          {t('agent.thinking')}
        </p>
      </>
    );
  if (steps.length === 0) return <p className="text-muted">{t('agent.noReasoning')}</p>;
  const sources = new Map(
    steps
      .flatMap((step) => step.sources)
      .map((source) => [source.id ?? source.url ?? source.name, source]),
  );
  return (
    <>
      {sources.size > 0 && <SourceNames sources={[...sources.values()]} />}
      <details>
        <summary className="min-h-8 cursor-pointer py-1 font-bold text-violet">
          {t('agent.showReasoning', { count: steps.length })}
        </summary>
        <StepList steps={steps} />
      </details>
    </>
  );
}

function StepList({ steps }: { steps: Step[] }) {
  const { t } = useTranslation();
  const nameOf = ({ kind, tool }: Step) => {
    if (kind === 'thought') return t('agent.thought');
    if (kind === 'search') return t('agent.web');
    return tools.includes(tool as Tool) ? t(`agent.tool.${tool as Tool}`) : tool;
  };
  return (
    <ol className="space-y-3">
      {steps.map((step, number) => {
        const Icon = icons[step.kind];
        return (
          <li key={number} className="flex gap-2">
            <Icon size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-violet" />
            <div className="min-w-0 break-words">
              <span className="font-bold">{nameOf(step)}</span>
              {step.kind === 'thought' ? (
                <p className="whitespace-pre-line text-muted">{step.text.replaceAll('**', '')}</p>
              ) : step.sources.length > 0 ? (
                <SourceNames sources={step.sources} />
              ) : (
                <p className="text-muted">{t('agent.nothingFound')}</p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** The names of what was read. Entries and documents open; pages do in a new tab. */
export function SourceNames({ sources }: { sources: Source[] }) {
  const { t, i18n } = useTranslation();
  const entries = useAllEntries();
  const documents = useDocuments();
  const [opened, setOpened] = useState<Entry | null>(null);
  const [all, setAll] = useState(false);
  const shown = all ? sources : sources.slice(0, SHOWN);
  const link = 'text-start text-violet underline underline-offset-2';

  const render = (source: Source) => {
    if (source.url)
      return (
        <a href={source.url} target="_blank" rel="noopener noreferrer" className={link}>
          {source.name}
        </a>
      );
    const entry = [...(entries.data ?? []), ...(documents.data ?? [])].find(
      ({ id }) => id === source.id,
    );
    if (entry)
      return (
        <button type="button" className={link} onClick={() => setOpened(entry)}>
          {source.name}
        </button>
      );
    // A metric has no entry: its code is its name.
    return i18n.exists(`metric.${source.name}`)
      ? t(`metric.${source.name as Metric}`)
      : source.name;
  };

  return (
    <>
      <ul className="flex flex-wrap gap-x-3 gap-y-1">
        {shown.map((source, number) => (
          <li key={number} className="min-w-0 break-words">
            {render(source)}
          </li>
        ))}
        {shown.length < sources.length && (
          <li>
            <button type="button" className={link} onClick={() => setAll(true)}>
              {t('agent.more', { count: sources.length - shown.length })}
            </button>
          </li>
        )}
      </ul>
      {opened && <EntryDetails entry={opened} onClose={() => setOpened(null)} />}
    </>
  );
}
