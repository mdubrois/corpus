import { MapPin } from 'lucide-react';
import { useState, type FormEvent, type InputHTMLAttributes } from 'react';
import { useTranslation } from 'react-i18next';

import type {
  AppointmentCategory,
  BodyPin,
  Entry,
  Metric,
  NoteDraft,
  Sport,
  Zone,
} from '../../shared/api/types';
import { toLocalInput, todayInput } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { control, primary, subtle } from '../../shared/ui/styles';
import ZoneOptions from '../body/ZoneOptions';
import { displayedLimits, useUnits } from '../metrics/metricDisplay';
import { metricKeys } from '../metrics/metricStyles';
import {
  appointmentCategories,
  formKinds,
  formZone,
  initialForm,
  noteLinks,
  sports,
  toRequest,
  type EntryForm,
  type FormKind,
  type NoteLink,
} from './entryForm';
import { ConditionsPicker, LinkPicker } from './LinkFields';
import { useSaveEntry } from './useEntries';
import { activityTitle } from './useEntryText';

const MAX_NAME = 200;
const MAX_TEXT = 2000;
/** A note can sum up a whole discussion. */
const MAX_NOTE = 8000;
const label = 'block text-sm font-bold';
const field = `mt-1 ${control}`;

function Field({ text, ...input }: { text: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className={label}>
      {text}
      <input className={field} {...input} />
    </label>
  );
}

/** Form to add an entry, or to correct one (its kind is then fixed). */
export default function EntryDialog({
  zone: initialZone,
  pin: initialPin,
  entry,
  draft,
  onClose,
  onSaved,
}: {
  zone?: Zone;
  pin?: BodyPin;
  entry?: Entry;
  /** A note proposed from a discussion, to check before it is added. */
  draft?: NoteDraft;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { t } = useTranslation();
  const save = useSaveEntry();
  const { system, unitOf } = useUnits();
  const imported = entry?.kind === 'activity' && entry.source ? entry : null;
  const importedTitle = imported ? activityTitle(imported, t) : '';
  const [form, setForm] = useState(() => {
    const initial = initialForm(entry, initialZone, system, draft);
    return { ...initial, name: initial.name || importedTitle };
  });
  const set = (changes: Partial<EntryForm>) => setForm((current) => ({ ...current, ...changes }));
  const { kind } = form;
  const zone = formZone(form);

  // The exact spot pinned on the 3D body belongs to its zone: choosing another zone in
  // the list drops it.
  const pinned =
    entry && 'zone' in entry
      ? { zone: entry.zone, pin: entry.pin }
      : { zone: initialZone, pin: initialPin };
  const pin = pinned.pin && zone === pinned.zone ? pinned.pin : undefined;
  const hasZone = kind === 'symptom' || kind === 'condition' || kind === 'note';

  // What was chosen in a list already names the entry: typing a name is then optional.
  const defaultName =
    kind === 'symptom' && zone
      ? t(`zones.${zone}`)
      : kind === 'activity'
        ? importedTitle || t(`sport.${form.sport}`)
        : kind === 'measurement' && form.metric
          ? t(`metric.${form.metric}`)
          : kind === 'appointment' && form.appointmentCategory
            ? t(`appointmentCategory.${form.appointmentCategory}`)
            : '';
  const fromSource =
    (entry?.kind === 'medication' || entry?.kind === 'food_supplement') &&
    entry.source !== 'manual';
  const hasPeriod = kind === 'condition' || kind === 'food_supplement' || kind === 'medication';
  const hasConditions =
    kind === 'symptom' || kind === 'note' || kind === 'medication' || kind === 'appointment';

  const linkFields: NoteLink[] =
    kind === 'note'
      ? (Object.keys(noteLinks) as NoteLink[])
      : kind === 'symptom'
        ? ['activity_ids']
        : [];

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    const request = toRequest(form, defaultName, { entry, pin, system });
    // Left as it was, the title of an import is not a name that the user gave: it keeps
    // following the source and the language of the app.
    if (imported && request.name === importedTitle) request.name = '';
    save.mutate(
      { id: entry?.id, entry: request },
      {
        onSuccess: () => {
          onSaved(t(entry ? 'entry.updated' : draft ? 'agent.noteSaved' : 'entry.added'));
          onClose();
        },
      },
    );
  };

  return (
    <Dialog
      title={t(entry ? 'entry.edit' : draft ? 'agent.reviewNote' : 'entry.add')}
      onClose={onClose}
      wide={Boolean(draft)}
    >
      <form className="space-y-4" onSubmit={onSubmit}>
        {draft && (
          <p className="text-sm text-muted">
            {t('agent.reviewNoteText')} {t('agent.disclaimer')}
          </p>
        )}
        {!entry && !draft && (
          <label className={label}>
            {t('entry.type')}
            <select
              className={field}
              value={kind}
              onChange={(event) => set({ kind: event.target.value as FormKind })}
            >
              {formKinds.map((key) => (
                <option key={key} value={key}>
                  {t(`kind.${key}`)}
                </option>
              ))}
            </select>
          </label>
        )}

        {hasZone && (
          <label className={label}>
            {t(kind === 'symptom' ? 'entry.zone' : 'entry.optionalZone')}
            <select
              className={field}
              value={zone}
              onChange={(event) => set({ zone: event.target.value as Zone | '' })}
            >
              {kind !== 'symptom' && <option value="">{t('entry.noZone')}</option>}
              <ZoneOptions selected={zone || undefined} />
            </select>
            {pin && (
              <span className="mt-1.5 flex items-center gap-1.5 text-sm font-normal text-muted">
                <MapPin size={14} aria-hidden="true" className="text-violet" />
                {t('entry.pinned')}
              </span>
            )}
          </label>
        )}

        {kind === 'symptom' && (
          <label className={label}>
            {t('entry.severity', { value: form.severity })}
            <input
              type="range"
              min="0"
              max="10"
              className="block h-11 w-full accent-violet"
              value={form.severity}
              onChange={(event) => set({ severity: Number(event.target.value) })}
            />
          </label>
        )}

        {kind === 'measurement' && (
          <label className={label}>
            {t('entry.metric')}
            <select
              className={field}
              value={form.metric}
              onChange={(event) => set({ metric: event.target.value as Metric | '' })}
            >
              {metricKeys.map((key) => (
                <option key={key} value={key}>
                  {t(`metric.${key}`)}
                </option>
              ))}
              <option value="">{t('entry.otherMetric')}</option>
            </select>
          </label>
        )}

        {imported && <p className="text-sm text-muted">{t('entry.importedActivity')}</p>}
        {kind === 'activity' && !imported && (
          <label className={label}>
            {t('entry.sport')}
            <select
              className={field}
              value={form.sport}
              onChange={(event) => set({ sport: event.target.value as Sport })}
            >
              {sports.map((key) => (
                <option key={key} value={key}>
                  {t(`sport.${key}`)}
                </option>
              ))}
            </select>
          </label>
        )}

        {kind === 'appointment' && (
          <label className={label}>
            {t('entry.optionalCategory')}
            <select
              className={field}
              value={form.appointmentCategory}
              onChange={(event) =>
                set({ appointmentCategory: event.target.value as AppointmentCategory | '' })
              }
            >
              <option value="">{t('entry.noCategory')}</option>
              {appointmentCategories.map((key) => (
                <option key={key} value={key}>
                  {t(`appointmentCategory.${key}`)}
                </option>
              ))}
            </select>
          </label>
        )}

        {fromSource ? (
          <p className="font-bold">{entry.name}</p>
        ) : (
          <Field
            text={t('entry.name')}
            value={form.name}
            placeholder={defaultName}
            maxLength={MAX_NAME}
            required={!defaultName}
            onChange={(event) => set({ name: event.target.value })}
          />
        )}

        {kind === 'measurement' && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              text={
                form.metric
                  ? t('entry.value', { unit: unitOf(form.metric) })
                  : t('entry.plainValue')
              }
              type="number"
              {...(form.metric ? displayedLimits(form.metric, system) : { step: 'any' })}
              value={form.value}
              onChange={(event) => set({ value: event.target.value })}
              required
            />
            {!form.metric && (
              <Field
                text={t('entry.unit')}
                value={form.unit}
                maxLength={20}
                placeholder={t('entry.unitHint')}
                onChange={(event) => set({ unit: event.target.value })}
                required
              />
            )}
          </div>
        )}

        {kind === 'food_supplement' && !fromSource && (
          <>
            <Field
              text={t('foodSupplements.brand')}
              maxLength={MAX_NAME}
              value={form.brand}
              onChange={(event) => set({ brand: event.target.value })}
            />
            <label className={label}>
              {t('foodSupplements.ingredientLines')}
              <textarea
                className={`${field} py-2 font-normal`}
                rows={4}
                value={form.ingredients}
                onChange={(event) => set({ ingredients: event.target.value })}
              />
            </label>
          </>
        )}

        {kind === 'food_supplement' && (
          <label className={label}>
            {t('foodSupplements.nutrientLines')}
            <textarea
              className={`${field} py-2 font-normal`}
              rows={3}
              value={form.nutrients}
              onChange={(event) => set({ nutrients: event.target.value })}
              placeholder={t('foodSupplements.nutrientHint')}
            />
          </label>
        )}

        {(kind === 'medication' || kind === 'food_supplement') && (
          <Field
            text={t('medications.dosage')}
            maxLength={200}
            value={form.posology}
            onChange={(event) => set({ posology: event.target.value })}
          />
        )}

        <label className={label}>
          {t('entry.description')}
          <textarea
            className={`${field} py-2 font-normal`}
            rows={draft ? 14 : kind === 'note' ? 5 : 3}
            maxLength={kind === 'note' ? MAX_NOTE : MAX_TEXT}
            value={form.description}
            onChange={(event) => set({ description: event.target.value })}
          />
        </label>

        {hasPeriod ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              text={t('entry.startDate')}
              type="date"
              max={todayInput()}
              value={form.startDate}
              onChange={(event) => set({ startDate: event.target.value })}
              required
            />
            <Field
              text={t('entry.endDate')}
              type="date"
              min={form.startDate}
              value={form.endDate}
              onChange={(event) => set({ endDate: event.target.value })}
            />
          </div>
        ) : imported ? null : kind === 'activity' ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              text={t('entry.startTime')}
              type="datetime-local"
              value={form.startTime}
              onChange={(event) => set({ startTime: event.target.value })}
              required
            />
            <Field
              text={t('entry.endTime')}
              type="datetime-local"
              min={form.startTime}
              max={toLocalInput(new Date())}
              value={form.endTime}
              onChange={(event) => set({ endTime: event.target.value })}
              required
            />
            <Field
              text={t('entry.distance')}
              type="number"
              min={0}
              max={2000}
              step="any"
              value={form.distanceKm}
              onChange={(event) => set({ distanceKm: event.target.value })}
            />
            <Field
              text={t('entry.calories')}
              type="number"
              min={0}
              max={50_000}
              step="any"
              value={form.calories}
              onChange={(event) => set({ calories: event.target.value })}
            />
          </div>
        ) : (
          <Field
            text={t('entry.date')}
            type="datetime-local"
            // Appointments are the only entries that can be planned.
            max={kind === 'appointment' ? undefined : toLocalInput(new Date())}
            value={form.dateTime}
            onChange={(event) => set({ dateTime: event.target.value })}
            required
          />
        )}

        {hasConditions && (
          <ConditionsPicker
            value={form.conditionIds}
            onChange={(conditionIds) => set({ conditionIds })}
          />
        )}

        {linkFields.length > 0 && (
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-bold">{t('entry.links')}</legend>
            {linkFields.map((link) => (
              <LinkPicker
                key={link}
                kind={noteLinks[link]}
                value={form.links[link]}
                onChange={(ids) => set({ links: { ...form.links, [link]: ids } })}
              />
            ))}
          </fieldset>
        )}

        <FormError error={save.error} />
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={subtle} onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className={primary} disabled={save.isPending}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
