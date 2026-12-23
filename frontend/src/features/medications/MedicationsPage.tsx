import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { EntryRequest } from '../../shared/api/types';
import { todayInput } from '../../shared/i18n/format';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { control, panel, primary, sectionTitle, subtle, twoColumns } from '../../shared/ui/styles';
import { ConditionsPicker } from '../entries/LinkFields';
import { useEntries, useSaveEntry } from '../entries/useEntries';
import { useShell } from '../layout/shellContext';
import EntryRow from '../timeline/EntryRow';

const label = 'block text-sm font-bold';

export default function MedicationsPage() {
  const { t } = useTranslation();
  const { notify } = useShell();
  const sources = useQuery({
    queryKey: ['medication-sources'],
    queryFn: api.medicationSources,
    staleTime: Infinity,
  });
  const search = useMutation({ mutationFn: api.searchMedications });
  const save = useSaveEntry();
  const mine = useEntries('medication');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [manual, setManual] = useState(false);
  const [name, setName] = useState('');
  const [dosage, setDosage] = useState('');
  const [startDate, setStartDate] = useState(todayInput);
  const [endDate, setEndDate] = useState('');
  const [conditionIds, setConditionIds] = useState<string[]>([]);

  const results = manual ? undefined : search.data?.items;
  const ready = manual ? name.trim() !== '' : selected !== null;

  const onSearch = (event: FormEvent) => {
    event.preventDefault();
    setSelected(null);
    setManual(false);
    search.mutate(query.trim());
  };

  const onSave = (event: FormEvent) => {
    event.preventDefault();
    const entry: EntryRequest = {
      kind: 'medication',
      description: '',
      start_date: startDate,
      end_date: endDate || null,
      posology: dosage,
      condition_ids: conditionIds,
      ...(manual ? { name: name.trim() } : { medication_id: selected }),
    };
    save.mutate(
      { entry },
      {
        onSuccess: () => {
          setSelected(null);
          setManual(false);
          setName('');
          setDosage('');
          setStartDate(todayInput());
          setEndDate('');
          setConditionIds([]);
          notify(t('medications.saved'));
        },
      },
    );
  };

  return (
    <div className={twoColumns}>
      <section className={`${panel} space-y-4 p-5 sm:p-6`}>
        <p className="text-muted">{t('medications.intro')}</p>
        <form className="flex flex-wrap items-end gap-2" onSubmit={onSearch}>
          <label className={`${label} min-w-0 flex-1 basis-56`}>
            {t('medications.search')}
            <input
              type="search"
              className={`mt-2 ${control}`}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              minLength={3}
              maxLength={100}
              required
            />
          </label>
          <button type="submit" className={primary} disabled={search.isPending}>
            {t('medications.submit')}
          </button>
        </form>
        {search.isPending && <Loading />}
        {!manual && <FormError error={search.error} />}

        <form className="space-y-4" onSubmit={onSave}>
          {results && results.length > 0 && (
            <fieldset>
              <legend className="mb-2 text-sm font-bold">{t('medications.results')}</legend>
              <div className="max-h-80 space-y-2 overflow-y-auto p-1">
                {results.map((item) => (
                  <label
                    key={item.id}
                    className="flex min-h-11 items-center gap-3 rounded-xl border border-line px-3 py-2"
                  >
                    <input
                      type="radio"
                      name="medication"
                      className="accent-violet"
                      checked={selected === item.id}
                      onChange={() => setSelected(item.id)}
                    />
                    {/* Reference text stays in the language of its source. */}
                    <span className="min-w-0 text-sm">
                      <span lang={item.language} className="font-bold">
                        {item.name}
                      </span>
                      <span lang={item.language} className="block text-muted">
                        {item.ingredients.join(', ')}
                      </span>
                      {!item.marketed && (
                        <span className="block text-muted">{t('medications.notMarketed')}</span>
                      )}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {results?.length === 0 && <p className="text-muted">{t('medications.noResults')}</p>}
          {manual && (
            <label className={label}>
              {t('medications.manualName')}
              <input
                className={`mt-1 ${control}`}
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={200}
                required
                autoFocus
              />
            </label>
          )}
          {(manual || selected) && (
            <label className={label}>
              {t('medications.dosage')}
              <input
                className={`mt-1 ${control}`}
                value={dosage}
                onChange={(event) => setDosage(event.target.value)}
                placeholder={t('medications.dosageHint')}
                maxLength={200}
              />
            </label>
          )}
          {(manual || selected) && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={label}>
                {t('entry.startDate')}
                <input
                  type="date"
                  className={`mt-1 ${control}`}
                  max={todayInput()}
                  value={startDate}
                  onChange={(event) => setStartDate(event.target.value)}
                  required
                />
              </label>
              <label className={label}>
                {t('entry.endDate')}
                <input
                  type="date"
                  className={`mt-1 ${control}`}
                  min={startDate}
                  value={endDate}
                  onChange={(event) => setEndDate(event.target.value)}
                />
              </label>
            </div>
          )}
          {(manual || selected) && (
            <ConditionsPicker value={conditionIds} onChange={setConditionIds} />
          )}
          <FormError error={save.error} />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={primary} disabled={!ready || save.isPending}>
              {t('medications.add')}
            </button>
            {!manual && (
              <button type="button" className={subtle} onClick={() => setManual(true)}>
                {t('medications.manual')}
              </button>
            )}
          </div>
        </form>
        {sources.data?.map((source) => (
          <p key={source.id} className="text-xs text-muted">
            {t('medications.attribution', { name: source.name, licence: source.licence })}
          </p>
        ))}
      </section>

      <section className={`${panel} p-5 sm:p-6`}>
        <h2 className={sectionTitle}>{t('medications.mine')}</h2>
        {mine.isPending && <Loading />}
        {mine.isError && <LoadError error={mine.error} onRetry={() => void mine.refetch()} />}
        <ul className="mt-3 divide-y divide-line">
          {mine.data?.items.map((entry) => (
            <EntryRow key={entry.id} entry={entry} editable />
          ))}
        </ul>
        {mine.data?.items.length === 0 && (
          <p className="py-2 text-sm text-muted">{t('medications.none')}</p>
        )}
      </section>
    </div>
  );
}
