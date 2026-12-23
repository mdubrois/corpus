import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry, MimeType } from '../../shared/api/types';
import { FormError } from '../../shared/ui/States';
import { useDebounced } from '../../shared/ui/useDebounced';
import { control, subtle } from '../../shared/ui/styles';
import { formatEntryDate } from '../entries/entryDate';
import { useAppointments, useConditions } from '../entries/useEntries';
import { useEntryText } from '../entries/useEntryText';
import EntryRow from '../timeline/EntryRow';
import type { Period, Range } from '../timeline/period';
import PeriodFields from '../timeline/PeriodFields';
import { extensions } from './documentType';
import { filterDocuments } from './filter';
import { useContentSearch } from './useDocuments';

interface Option {
  value: string;
  text: string;
}

/** The documents, with a bar to filter them. All are loaded; only their content is
 * searched by the server. */
export default function DocumentList({ documents }: { documents: DocumentEntry[] }) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const [name, setName] = useState('');
  const words = useDebounced(name.trim());
  const search = useContentSearch(words);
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
  const shown = filterDocuments(
    documents,
    {
      name,
      range,
      conditionId: conditionId ?? null,
      appointmentId: appointmentId ?? null,
      mimeType: (type ?? null) as MimeType | null,
    },
    words === name.trim() ? search.data : undefined,
  );

  return (
    <>
      <div role="search" className="mt-4 flex flex-wrap items-end gap-2">
        <input
          type="search"
          aria-label={t('documents.filter.search')}
          placeholder={t('documents.filter.search')}
          className={`${control} min-w-52 flex-1 basis-52`}
          maxLength={200}
          autoComplete="off"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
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
      <FormError error={search.error} />
      <ul className="mt-3 divide-y divide-line">
        {shown.map((document) => (
          <EntryRow key={document.id} entry={document} editable />
        ))}
        {!shown.length && (
          <li className="py-4 text-sm text-muted">{t('documents.filter.noMatch')}</li>
        )}
      </ul>
    </>
  );
}
