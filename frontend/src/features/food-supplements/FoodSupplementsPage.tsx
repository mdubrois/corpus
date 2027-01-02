import { useMutation, useQuery } from '@tanstack/react-query';
import { Camera } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { EntryRequest, FoodSupplementProduct, SupplementLabel } from '../../shared/api/types';
import { formatList, todayInput } from '../../shared/i18n/format';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { control, panel, primary, sectionTitle, subtle, twoColumns } from '../../shared/ui/styles';
import { toLines } from '../entries/entryForm';
import { useEntries, useSaveEntry } from '../entries/useEntries';
import { useShell } from '../layout/shellContext';
import EntryRow from '../timeline/EntryRow';
import LabelPhoto from './LabelPhoto';

const label = 'block text-sm font-bold';
const field = `mt-1 ${control}`;

/** How the supplement is given: found in the source, typed, or read on a photo. */
type Way = 'search' | 'manual' | 'photo';

const emptyForm = () => ({
  name: '',
  brand: '',
  posology: '',
  ingredients: '',
  nutrients: '',
  startDate: todayInput(),
  endDate: '',
});

export default function FoodSupplementsPage() {
  const { t } = useTranslation();
  const { notify } = useShell();
  const sources = useQuery({
    queryKey: ['food-supplement-sources'],
    queryFn: api.foodSupplementSources,
    staleTime: Infinity,
  });
  const search = useMutation({ mutationFn: api.searchFoodSupplements });
  const save = useSaveEntry();
  const mine = useEntries('food_supplement');
  const [query, setQuery] = useState('');
  const [way, setWay] = useState<Way>('search');
  const [selected, setSelected] = useState<FoodSupplementProduct | null>(null);
  const [fromPhoto, setFromPhoto] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const set = (changes: Partial<typeof form>) => setForm((current) => ({ ...current, ...changes }));

  const results = way === 'search' ? search.data?.items : undefined;
  const typed = way === 'manual';
  const name = (typed ? form.name : (selected?.name ?? '')).trim();
  const taken = (mine.data?.items ?? []).some(
    (entry) =>
      entry.kind === 'food_supplement' &&
      name !== '' &&
      entry.name.toLowerCase() === name.toLowerCase() &&
      (!entry.end_date || entry.end_date >= todayInput()),
  );

  const choose = (next: Way) => {
    setWay(next);
    // What the product filled in does not belong to the next one.
    if (selected) set({ posology: '', nutrients: '' });
    setSelected(null);
    setFromPhoto(false);
    save.reset();
  };

  const onSearch = (event: FormEvent) => {
    event.preventDefault();
    choose('search');
    search.mutate(query.trim());
  };

  const onRead = (read: SupplementLabel) => {
    choose('manual');
    setFromPhoto(true);
    set({
      ...read,
      ingredients: read.ingredients.join('\n'),
      nutrients: read.nutrients.join('\n'),
    });
  };

  const onSave = (event: FormEvent) => {
    event.preventDefault();
    const entry: EntryRequest = {
      kind: 'food_supplement',
      description: '',
      start_date: form.startDate,
      end_date: form.endDate || null,
      posology: form.posology,
      nutrients: toLines(form.nutrients),
      ...(selected
        ? { supplement_id: selected.id, brand: '', ingredients: [] }
        : { name, brand: form.brand, ingredients: toLines(form.ingredients) }),
    };
    save.mutate(
      { entry },
      {
        onSuccess: () => {
          choose('search');
          setForm(emptyForm());
          notify(t('foodSupplements.saved'));
        },
      },
    );
  };

  return (
    <div className={twoColumns}>
      <section className={`${panel} space-y-4 p-5 sm:p-6`}>
        <p className="text-muted">{t('foodSupplements.intro')}</p>
        <form className="flex flex-wrap items-end gap-2" onSubmit={onSearch}>
          <label className={`${label} min-w-0 flex-1 basis-56`}>
            {t('foodSupplements.search')}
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
            {t('foodSupplements.submit')}
          </button>
        </form>
        {search.isPending && <Loading />}
        {way === 'search' && <FormError error={search.error} />}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className={subtle}
            aria-pressed={way === 'photo'}
            onClick={() => choose('photo')}
          >
            <Camera size={16} aria-hidden="true" />
            {t('foodSupplements.readPhoto')}
          </button>
          <button
            type="button"
            className={subtle}
            aria-pressed={typed}
            onClick={() => choose('manual')}
          >
            {t('foodSupplements.manual')}
          </button>
        </div>
        {way === 'photo' && <LabelPhoto onRead={onRead} />}

        <form className="space-y-4" onSubmit={onSave}>
          {results && results.length > 0 && (
            <fieldset>
              <legend className="mb-2 text-sm font-bold">{t('foodSupplements.results')}</legend>
              <div className="max-h-80 space-y-2 overflow-y-auto p-1">
                {results.map((item) => (
                  <label
                    key={item.id}
                    className="flex min-h-11 items-center gap-3 rounded-xl border border-line px-3 py-2"
                  >
                    <input
                      type="radio"
                      name="food-supplement"
                      className="accent-violet"
                      checked={selected?.id === item.id}
                      onChange={() => {
                        setSelected(item);
                        set({ posology: item.daily_dose, nutrients: item.nutrients.join('\n') });
                      }}
                    />
                    {/* Reference text stays in the language of its source. */}
                    <span className="min-w-0 text-sm break-words">
                      <span lang={item.language} className="font-bold">
                        {item.name}
                      </span>
                      <span lang={item.language} className="block text-muted">
                        {[item.brand, item.form].filter(Boolean).join(' · ')}
                      </span>
                      {item.nutrients.length > 0 && (
                        <span lang={item.language} className="block">
                          {formatList(item.nutrients)}
                        </span>
                      )}
                      <span lang={item.language} className="block text-muted">
                        {formatList(item.ingredients)}
                      </span>
                      {!item.marketed && (
                        <span className="block text-muted">{t('foodSupplements.withdrawn')}</span>
                      )}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          {results?.length === 0 && <p className="text-muted">{t('foodSupplements.noResults')}</p>}
          {typed && fromPhoto && (
            <p role="status" className="text-sm font-bold">
              {t('foodSupplements.check')}
            </p>
          )}
          {typed && (
            <>
              <label className={label}>
                {t('foodSupplements.name')}
                <input
                  className={field}
                  value={form.name}
                  onChange={(event) => set({ name: event.target.value })}
                  maxLength={200}
                  required
                  autoFocus
                />
              </label>
              <label className={label}>
                {t('foodSupplements.brand')}
                <input
                  className={field}
                  value={form.brand}
                  onChange={(event) => set({ brand: event.target.value })}
                  maxLength={200}
                />
              </label>
              <label className={label}>
                {t('foodSupplements.ingredientLines')}
                <textarea
                  className={`${field} py-2 font-normal`}
                  rows={5}
                  value={form.ingredients}
                  onChange={(event) => set({ ingredients: event.target.value })}
                />
              </label>
            </>
          )}
          {(typed || selected) && (
            <>
              <label className={label}>
                {t('foodSupplements.nutrientLines')}
                <textarea
                  className={`${field} py-2 font-normal`}
                  rows={4}
                  value={form.nutrients}
                  onChange={(event) => set({ nutrients: event.target.value })}
                  placeholder={t('foodSupplements.nutrientHint')}
                />
              </label>
              <label className={label}>
                {t('foodSupplements.dosage')}
                <input
                  className={field}
                  value={form.posology}
                  onChange={(event) => set({ posology: event.target.value })}
                  placeholder={t('foodSupplements.dosageHint')}
                  maxLength={200}
                />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className={label}>
                  {t('entry.startDate')}
                  <input
                    type="date"
                    className={field}
                    max={todayInput()}
                    value={form.startDate}
                    onChange={(event) => set({ startDate: event.target.value })}
                    required
                  />
                </label>
                <label className={label}>
                  {t('entry.endDate')}
                  <input
                    type="date"
                    className={field}
                    min={form.startDate}
                    value={form.endDate}
                    onChange={(event) => set({ endDate: event.target.value })}
                  />
                </label>
              </div>
              {taken && (
                <p role="status" className="text-sm font-bold">
                  {t('foodSupplements.taken')}
                </p>
              )}
              <FormError error={save.error} />
              <button type="submit" className={primary} disabled={!name || save.isPending}>
                {t('foodSupplements.add')}
              </button>
            </>
          )}
        </form>
        {sources.data?.map((source) => (
          <p key={source.id} className="text-xs text-muted">
            {t('foodSupplements.attribution', { name: source.name, licence: source.licence })}
          </p>
        ))}
      </section>

      <section className={`${panel} p-5 sm:p-6`}>
        <h2 className={sectionTitle}>{t('foodSupplements.mine')}</h2>
        {mine.isPending && <Loading />}
        {mine.isError && <LoadError error={mine.error} onRetry={() => void mine.refetch()} />}
        <ul className="mt-3 divide-y divide-line">
          {mine.data?.items.map((entry) => (
            <EntryRow key={entry.id} entry={entry} editable />
          ))}
        </ul>
        {mine.data?.items.length === 0 && (
          <p className="py-2 text-sm text-muted">{t('foodSupplements.none')}</p>
        )}
      </section>
    </div>
  );
}
