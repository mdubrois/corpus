import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { EntryKind } from '../../shared/api/types';
import { FormError, Loading } from '../../shared/ui/States';
import { control } from '../../shared/ui/styles';
import { useDebounced } from '../../shared/ui/useDebounced';
import { formatEntryDate } from './entryDate';
import { MAX_PAGE, useEntries } from './useEntries';
import { useEntryText } from './useEntryText';

/** Same limit as MAX_LINKS in the backend, which has the last word. */
const MAX_LINKS = 50;

/** Conditions an entry is linked to. */
export function ConditionsPicker({
  value,
  onChange,
  filterable = false,
}: {
  value: string[];
  onChange: (ids: string[]) => void;
  filterable?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-bold">{t('entry.conditions')}</legend>
      {filterable ? (
        <FilteredPicker kind="condition" value={value} onChange={onChange} />
      ) : (
        <LinkPicker kind="condition" value={value} onChange={onChange} />
      )}
    </fieldset>
  );
}

/** Entries of one kind to link, loaded once the list is opened. */
export function LinkPicker({
  kind,
  value,
  onChange,
}: {
  kind: EntryKind;
  value: string[];
  onChange: (ids: string[]) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <details
      className="rounded-xl border border-line px-3"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="min-h-11 cursor-pointer py-3 text-sm">
        {t('entry.linkCount', { kind: t(`kind.${kind}`), value: value.length })}
      </summary>
      {open && <Choices kind={kind} value={value} onChange={onChange} />}
    </details>
  );
}

/** Entries of one kind to link, always shown, narrowed by name. */
export function FilteredPicker({
  kind,
  value,
  onChange,
}: {
  kind: 'appointment' | 'condition';
  value: string[];
  onChange: (ids: string[]) => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  return (
    <div className="rounded-xl border border-line p-3">
      <input
        type="search"
        className={`${control} text-sm`}
        aria-label={t(`entry.filter.${kind}`)}
        placeholder={t(`entry.filter.${kind}`)}
        maxLength={200}
        autoComplete="off"
        value={name}
        onChange={(event) => setName(event.target.value)}
        // Enter would otherwise send the whole form.
        onKeyDown={(event) => event.key === 'Enter' && event.preventDefault()}
      />
      <p role="status" className="py-2 text-sm">
        {t('entry.linkCount', { kind: t(`kind.${kind}`), value: value.length })}
      </p>
      <Choices kind={kind} value={value} onChange={onChange} name={name.trim()} compact />
    </div>
  );
}

function Choices({
  kind,
  value,
  onChange,
  name = '',
  compact = false,
}: {
  kind: EntryKind;
  value: string[];
  onChange: (ids: string[]) => void;
  name?: string;
  /** One line per entry, five of them in view. */
  compact?: boolean;
}) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  // Searched by the server, which also finds entries beyond the first page.
  const typed = useDebounced(name);
  const entries = useEntries(kind, MAX_PAGE, false, typed ? { name: typed } : null);
  if (entries.isPending) return <Loading />;
  if (entries.isError) return <FormError error={entries.error} />;
  if (!entries.data.items.length) {
    return (
      <p className="pb-3 text-sm text-muted">
        {t(typed ? 'entry.noMatch' : 'entry.nothingToLink')}
      </p>
    );
  }
  return (
    <div className={compact ? 'max-h-55 overflow-y-auto' : 'max-h-52 overflow-y-auto pb-2'}>
      {entries.data.items.map((entry) => {
        const checked = value.includes(entry.id);
        return (
          <label
            key={entry.id}
            className={`flex items-center gap-3 text-sm ${compact ? 'h-11' : 'min-h-11'}`}
          >
            <input
              type="checkbox"
              className="accent-violet"
              checked={checked}
              disabled={!checked && value.length >= MAX_LINKS}
              onChange={() =>
                onChange(checked ? value.filter((id) => id !== entry.id) : [...value, entry.id])
              }
            />
            <span
              className={compact ? 'min-w-0 truncate' : 'min-w-0 break-words'}
              title={compact ? entryText(entry).title : undefined}
            >
              {entryText(entry).title} <span className="text-muted">{formatEntryDate(entry)}</span>
            </span>
          </label>
        );
      })}
    </div>
  );
}
