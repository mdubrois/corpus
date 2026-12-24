import { Sparkles } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry, MimeType } from '../../shared/api/types';
import { FormError, Loading } from '../../shared/ui/States';
import { useDebounced } from '../../shared/ui/useDebounced';
import { control, primary, subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import ConsentCard from '../consent/ConsentCard';
import { formatEntryDate } from '../entries/entryDate';
import { useAppointments, useConditions } from '../entries/useEntries';
import { useEntryText } from '../entries/useEntryText';
import EntryRow from '../timeline/EntryRow';
import type { Period, Range } from '../timeline/period';
import PeriodFields from '../timeline/PeriodFields';
import { extensions } from './documentType';
import { filterDocuments } from './filter';
import SearchAnswer, { SearchProgress } from './SearchAnswer';
import { useDocumentAnswer, useDocumentSearch } from './useDocuments';

interface Option {
  value: string;
  text: string;
}

/** The documents, with a bar to filter them. All are loaded; their content is searched
 * by the server, by words and by meaning. */
export default function DocumentList({ documents }: { documents: DocumentEntry[] }) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const [name, setName] = useState('');
  // The words are searched in the content while typing; the AI only on Enter.
  const [question, setQuestion] = useState('');
  const typed = useDebounced(name.trim());
  const [aiChosen, setAiChosen] = useState(false);
  const { data: session } = useSession();
  const hasAi = session?.agent === 'claude';
  const consented = Boolean(session?.consents.ai_analysis);
  const ai = aiChosen && hasAi && consented;
  const words = ai ? question : typed;
  const [period, setPeriod] = useState<Period>('all');
  const [range, setRange] = useState<Range>({ from: '', to: '' });
  const [condition, setCondition] = useState('');
  const [appointment, setAppointment] = useState('');
  const [mimeType, setMimeType] = useState('');
  const conditions = useConditions();
  const appointments = useAppointments(true).data ?? [];

  // Only what at least one document has.
  const linkedConditions = new Set(documents.flatMap((item) => item.condition_ids));
  const linkedAppointments = new Set(documents.flatMap((item) => item.appointment_ids));
  const types = new Set(documents.map((item) => item.mime_type));
  const selects = [
    {
      label: t('timeline.condition'),
      any: t('timeline.anyCondition'),
      chosen: condition,
      choose: setCondition,
      options: conditions
        .filter(({ id }) => linkedConditions.has(id))
        .map((item): Option => ({ value: item.id, text: entryText(item).title })),
    },
    {
      label: t('documents.filter.appointment'),
      any: t('documents.filter.anyAppointment'),
      chosen: appointment,
      choose: setAppointment,
      options: appointments
        .filter(({ id }) => linkedAppointments.has(id))
        .reverse() // most recent first
        .map((item): Option => ({
          value: item.id,
          text: `${entryText(item).title} · ${formatEntryDate(item)}`,
        })),
    },
    {
      label: t('documents.filter.type'),
      any: t('documents.filter.anyType'),
      chosen: mimeType,
      choose: setMimeType,
      options: (Object.keys(extensions) as MimeType[])
        .filter((type) => types.has(type))
        .map((type): Option => ({ value: type, text: extensions[type].toUpperCase() })),
    },
  ].map((select) => ({
    ...select,
    // One that is gone in the meantime no longer filters.
    chosen: select.options.some(({ value }) => value === select.chosen) ? select.chosen : '',
  }));
  const [conditionId, appointmentId, type] = selects.map(({ chosen }) => chosen || null);
  // What the other filters keep: the search looks in these only.
  const filter = {
    name: '',
    range,
    conditionId: conditionId ?? null,
    appointmentId: appointmentId ?? null,
    mimeType: (type ?? null) as MimeType | null,
  };
  const scoped = filterDocuments(documents, filter);
  const search = useDocumentSearch(
    words,
    ai,
    scoped.length === documents.length ? null : scoped.map(({ id }) => id),
  );
  const result = words && words === name.trim() ? search.data : undefined;
  const matches = new Map(
    result?.items.map((match, rank) => [match.document_id, { rank, passage: match.passage }]),
  );
  const answer = useDocumentAnswer(words, ai ? result?.items : undefined);
  // While typing, a simple search already filters on the names; a question for the AI
  // is not a name.
  const filtered = !ai
    ? filterDocuments(documents, { ...filter, name }, matches)
    : result
      ? scoped.filter(({ id }) => matches.has(id))
      : scoped;
  // While searching, the best match first; a match on a part of the name stays on top.
  const rank = (id: string) => matches.get(id)?.rank ?? -1;
  // Once the answer is written, only the documents the AI took it from are listed. Until
  // then, and if there is no answer, everything found is.
  const written = ai && result && !answer.isError && answer.data?.done ? answer.data : null;
  const shown = filtered
    .filter(({ id }) => !written || written.sourceIds.includes(id))
    .sort((a, b) => rank(a.id) - rank(b.id));

  return (
    <>
      <div role="search" className="mt-4 space-y-2">
        <form
          className="flex w-full items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setQuestion(name.trim());
          }}
        >
          <input
            type="search"
            enterKeyHint="search"
            aria-label={t('documents.filter.search')}
            placeholder={t(ai ? 'documents.ai.placeholder' : 'documents.filter.search')}
            className={`${control} min-w-0 flex-1`}
            maxLength={200}
            autoComplete="off"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          {hasAi && (
            <button
              type="button"
              aria-pressed={aiChosen}
              className={`${aiChosen ? primary : subtle} flex shrink-0 items-center gap-1.5`}
              onClick={() => {
                setAiChosen(!aiChosen);
                setQuestion(name.trim());
              }}
            >
              {t('documents.ai.button')}
              <Sparkles size={16} aria-hidden="true" />
            </button>
          )}
        </form>
        {aiChosen && hasAi && !consented && (
          <div className="max-w-2xl text-sm">
            <ConsentCard purpose="ai_analysis" granted={false} />
          </div>
        )}
        <div className="flex flex-wrap items-end gap-2">
          <PeriodFields
            label={t('documents.filter.added')}
            period={period}
            range={range}
            onChange={(chosen, days) => {
              setPeriod(chosen);
              setRange(days);
            }}
          />
          {selects.map(
            ({ label, any, chosen, choose, options }) =>
              options.length > 0 && (
                <select
                  key={label}
                  aria-label={label}
                  className={`${subtle} max-w-full sm:max-w-60`}
                  value={chosen}
                  onChange={(event) => choose(event.target.value)}
                >
                  <option value="">{any}</option>
                  {options.map(({ value, text }) => (
                    <option key={value} value={value}>
                      {text}
                    </option>
                  ))}
                </select>
              ),
          )}
        </div>
      </div>
      {search.isFetching &&
        (ai ? <SearchProgress step={t('documents.ai.searching')} /> : <Loading />)}
      <FormError error={search.error} />
      {answer.isFetching && (
        <SearchProgress
          step={
            !answer.data
              ? t('documents.ai.preparing')
              : answer.data.text
                ? t('documents.ai.writing')
                : t('documents.ai.reading', { count: answer.data.documents })
          }
        />
      )}
      {ai && result && answer.isError && (
        <div className="mt-3 space-y-1 text-sm font-bold">
          {/* What was written is dropped, but not a warning already given. */}
          {answer.data?.urgent && <p role="alert">{t('documents.ai.urgent')}</p>}
          <p>{t('documents.ai.answerFailed')}</p>
        </div>
      )}
      {ai && result && !answer.isError && answer.data && (
        <SearchAnswer answer={answer.data} documents={documents} />
      )}
      <ul className="mt-3 divide-y divide-line">
        {shown.map((document) => (
          <EntryRow
            key={document.id}
            entry={document}
            editable
            passage={matches.get(document.id)?.passage}
          />
        ))}
        {!shown.length && (
          <li className="py-4 text-sm text-muted">{t('documents.filter.noMatch')}</li>
        )}
      </ul>
    </>
  );
}
