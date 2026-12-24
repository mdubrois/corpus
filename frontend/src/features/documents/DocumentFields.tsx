import { useId } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentUpdate } from '../../shared/api/types';
import { control } from '../../shared/ui/styles';
import { ConditionsPicker, FilteredPicker } from '../entries/LinkFields';

const label = 'block text-sm font-bold';

/** What describes a document, and what it is linked to. */
export default function DocumentFields({
  value,
  onChange,
}: {
  value: DocumentUpdate;
  onChange: (value: DocumentUpdate) => void;
}) {
  const { t } = useTranslation();
  const hint = useId();
  return (
    <>
      <div>
        <label className={label}>
          {t('entry.name')}
          <input
            className={`mt-1 ${control}`}
            aria-describedby={hint}
            maxLength={200}
            autoComplete="off"
            value={value.name}
            onChange={(event) => onChange({ ...value, name: event.target.value })}
            required
          />
        </label>
        <p id={hint} className="mt-1 text-sm text-muted">
          {t('documents.nameHint')}
        </p>
      </div>
      <label className={label}>
        {t('entry.description')}
        <textarea
          className={`mt-1 ${control} py-2 font-normal`}
          rows={3}
          maxLength={2000}
          value={value.description}
          onChange={(event) => onChange({ ...value, description: event.target.value })}
        />
      </label>
      <fieldset>
        <legend className="mb-1 text-sm font-bold">{t('documents.appointments')}</legend>
        <FilteredPicker
          kind="appointment"
          value={value.appointment_ids ?? []}
          onChange={(ids) => onChange({ ...value, appointment_ids: ids })}
        />
      </fieldset>
      <ConditionsPicker
        filterable
        value={value.condition_ids ?? []}
        onChange={(ids) => onChange({ ...value, condition_ids: ids })}
      />
    </>
  );
}
