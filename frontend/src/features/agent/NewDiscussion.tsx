import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import type { Entry } from '../../shared/api/types';
import Dialog from '../../shared/ui/Dialog';
import { FormError, Loading } from '../../shared/ui/States';
import { control, primary } from '../../shared/ui/styles';
import { formatEntryDate } from '../entries/entryDate';
import { isUpcoming } from '../appointments/month';
import { useAppointments, useConditions, useEntries } from '../entries/useEntries';
import { useEntryText } from '../entries/useEntryText';
import { MAX_QUESTION } from './question';
import { useStart } from './useInvestigations';

/** A symptom, a condition or an appointment, and a first question about it. */
export default function NewDiscussion({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const entryText = useEntryText();
  const symptoms = useEntries('symptom');
  const conditions = useEntries('condition');
  const known = useConditions();
  const appointments = useAppointments(false);
  const start = useStart();
  const [entryId, setEntryId] = useState('');
  const [typed, setTyped] = useState<string | null>(null);

  // Trips are kept as appointments too.
  const visits = (appointments.data ?? []).filter(({ category }) => category !== 'travel');
  const groups: [string, Entry[]][] = [
    [t('agent.symptoms'), symptoms.data?.items ?? []],
    [t('agent.conditions'), conditions.data?.items ?? []],
    [t('agent.upcomingAppointments'), visits.filter(isUpcoming)],
    [t('agent.pastAppointments'), visits.filter((visit) => !isUpcoming(visit)).reverse()],
  ];
  const lists = [symptoms, conditions, appointments];
  const chosen = groups.flatMap(([, entries]) => entries).find(({ id }) => id === entryId);
  const suggested = () => {
    if (chosen?.kind === 'appointment')
      return isUpcoming(chosen) ? t('agent.askBeforeAppointment') : t('agent.askAfterAppointment');
    if (chosen?.kind === 'condition') return t('agent.askAboutCondition');
    return chosen ? t('agent.askAboutSymptom') : '';
  };
  /** Its title and date, with the conditions an appointment is linked to. */
  const labelOf = (entry: Entry) => {
    const linked = entry.kind === 'appointment' ? entry.condition_ids : [];
    const names = known.filter(({ id }) => linked.includes(id)).map(({ name }) => name);
    return [`${entryText(entry).title} (${formatEntryDate(entry)})`, ...names].join(' · ');
  };
  // A question to start with, until the user writes another one.
  const question = typed ?? suggested();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    start.mutate({ entryId, question }, { onSuccess: ({ id }) => void navigate(`/agent/${id}`) });
  };

  return (
    <Dialog title={t('agent.new')} onClose={onClose}>
      {lists.some(({ isPending }) => isPending) ? (
        <Loading />
      ) : groups.every(([, entries]) => entries.length === 0) ? (
        <>
          <FormError error={lists.find(({ error }) => error)?.error} />
          <p className="text-sm">{t('agent.nothingToDiscuss')}</p>
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4 text-sm">
          <label className="block">
            <span className="mb-1 block font-bold">{t('agent.subject')}</span>
            <select
              className={control}
              required
              value={entryId}
              onChange={(event) => setEntryId(event.target.value)}
            >
              <option value="">{t('agent.chooseSubject')}</option>
              {groups.map(
                ([name, entries]) =>
                  entries.length > 0 && (
                    <optgroup key={name} label={name}>
                      {entries.map((entry) => (
                        <option key={entry.id} value={entry.id}>
                          {labelOf(entry)}
                        </option>
                      ))}
                    </optgroup>
                  ),
              )}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block font-bold">{t('agent.question')}</span>
            <textarea
              className={`${control} py-2`}
              rows={3}
              required
              maxLength={MAX_QUESTION}
              value={question}
              onChange={(event) => setTyped(event.target.value)}
            />
          </label>
          <FormError error={start.error} />
          <button type="submit" className={primary} disabled={start.isPending}>
            {t('agent.start')}
          </button>
        </form>
      )}
    </Dialog>
  );
}
