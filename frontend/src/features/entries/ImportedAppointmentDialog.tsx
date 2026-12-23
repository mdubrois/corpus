import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { AppointmentCategory, Entry } from '../../shared/api/types';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { control, primary, subtle } from '../../shared/ui/styles';
import { formatEntryDate } from './entryDate';
import { appointmentCategories } from './entryForm';
import { ConditionsPicker } from './LinkFields';
import { useCorrectAppointment } from './useEntries';

/** What can be corrected on an imported appointment: the rest comes from the calendar. */
export default function ImportedAppointmentDialog({
  entry,
  onClose,
  onSaved,
}: {
  entry: Extract<Entry, { kind: 'appointment' }>;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const correct = useCorrectAppointment();
  const [category, setCategory] = useState(entry.category ?? 'other');
  const [conditionIds, setConditionIds] = useState(entry.condition_ids);

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    correct.mutate(
      { id: entry.id, category, condition_ids: conditionIds },
      {
        onSuccess: () => {
          onSaved();
          onClose();
        },
      },
    );
  };

  return (
    <Dialog title={t('entry.edit')} onClose={onClose}>
      <form className="space-y-4" onSubmit={onSubmit}>
        <div>
          <p className="font-bold break-words">{entry.name}</p>
          <p className="text-sm text-muted">{formatEntryDate(entry)}</p>
        </div>
        <label className="block text-sm font-bold">
          {t('entry.category')}
          <select
            className={`mt-1 ${control}`}
            value={category}
            onChange={(event) => setCategory(event.target.value as AppointmentCategory)}
          >
            {appointmentCategories.map((key) => (
              <option key={key} value={key}>
                {t(`appointmentCategory.${key}`)}
              </option>
            ))}
          </select>
        </label>
        <ConditionsPicker value={conditionIds} onChange={setConditionIds} />
        <p className="text-sm text-muted">{t('calendar.editHint')}</p>
        <FormError error={correct.error} />
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={subtle} onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className={primary} disabled={correct.isPending}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
