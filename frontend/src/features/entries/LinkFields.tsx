import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { EntryKind } from '../../shared/api/types';
import { FormError, Loading } from '../../shared/ui/States';
import { formatEntryDate } from './entryDate';
import { useEntries } from './useEntries';
import { useEntryText } from './useEntryText';

/** Same limit as MAX_LINKS in the backend, which has the last word. */
const MAX_LINKS = 50;

/** Conditions an entry is linked to. */
export function ConditionsPicker({
  value,
  onChange,
}: {
  value: string[];
  onChange: (ids: string[]) => void;
}) {
  const { t } = useTranslation();
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-bold">{t('entry.conditions')}</legend>
      <LinkPicker kind="condition" value={value} onChange={onChange} />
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

function Choices({
  kind,
  value,
  onChange,
}: {
  kind: EntryKind;
  value: string[];
  onChange: (ids: string[]) => void;
}) {
  const { t } = useTranslation();
  const entryText = useEntryText();
  const entries = useEntries(kind);
  if (entries.isPending) return <Loading />;
  if (entries.isError) return <FormError error={entries.error} />;
  if (!entries.data.items.length) {
    return <p className="pb-3 text-sm text-muted">{t('entry.nothingToLink')}</p>;
  }
  return (
    <div className="max-h-52 overflow-y-auto pb-2">
      {entries.data.items.map((entry) => {
        const checked = value.includes(entry.id);
        return (
          <label key={entry.id} className="flex min-h-11 items-center gap-3 text-sm">
            <input
              type="checkbox"
              className="accent-violet"
              checked={checked}
              disabled={!checked && value.length >= MAX_LINKS}
              onChange={() =>
                onChange(checked ? value.filter((id) => id !== entry.id) : [...value, entry.id])
              }
            />
            <span className="min-w-0 break-words">
              {entryText(entry).title} <span className="text-muted">{formatEntryDate(entry)}</span>
            </span>
          </label>
        );
      })}
    </div>
  );
}
