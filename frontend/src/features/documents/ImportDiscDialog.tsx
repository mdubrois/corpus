import { Disc3 } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { formatDay } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import { withoutIdentity, type Identity } from './anonymize/identity';
import { findSeries, type ImagingSeries } from './imaging/dicom';
import { openSeries } from './imaging/source';
import PageCanvas from './PageCanvas';
import type { Draft } from './ReviewFile';
import ReviewQueue from './ReviewQueue';
import { identityOf } from './useDocuments';

const MAX_NAME = 200;

/** Kinds of test, named like the categories of appointments. */
const CATEGORIES = {
  MR: 'mri',
  CT: 'ct_scan',
  CR: 'x_ray',
  DX: 'x_ray',
  US: 'ultrasound',
} as const;

type Step =
  | { name: 'choose' }
  | { name: 'searching'; done: number }
  | { name: 'found'; series: ImagingSeries[]; unreadable: number }
  | { name: 'review'; drafts: Draft[] };

/** An image from the middle of a series, where there is something to see. */
function Preview({ series }: { series: ImagingSeries }) {
  const source = useMemo(() => openSeries(series), [series]);
  return (
    <div aria-hidden="true" className="w-24 shrink-0 overflow-hidden rounded-lg bg-black">
      <PageCanvas source={source} page={Math.floor(source.pageCount / 2)} />
    </div>
  );
}

/** Choose a disc of medical imaging, then the series of images to keep. All of it is
 * read on this device. */
export default function ImportDiscDialog({
  appointmentIds = [],
  conditionIds = [],
  onClose,
  onSaved,
}: {
  appointmentIds?: string[];
  conditionIds?: string[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const [step, setStep] = useState<Step>({ name: 'choose' });
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set());
  const [error, setError] = useState<unknown>(null);
  const search = useRef<AbortController>(null);
  useEffect(() => () => search.current?.abort(), []);

  if (step.name === 'review')
    return (
      <ReviewQueue
        drafts={step.drafts}
        links={{ appointment_ids: appointmentIds, condition_ids: conditionIds }}
        onClose={onClose}
        onSaved={onSaved}
      />
    );

  /** What to hide: the disc can have another name than the account, like a birth name. */
  const identityOn = ({ patient }: ImagingSeries): Identity | null => {
    if (!session) return null;
    const own = identityOf(session);
    return {
      ...own,
      name: `${own.name} ${patient.name}`,
      birthDate: patient.birthDate ?? own.birthDate,
    };
  };
  const nameOf = (series: ImagingSeries, identity: Identity) => {
    const category = CATEGORIES[series.modality as keyof typeof CATEGORIES] ?? 'imaging';
    const parts = [t(`appointmentCategory.${category}`), series.study, series.description];
    const name = [...new Set(parts.map((part) => withoutIdentity(part, identity)))]
      .filter(Boolean)
      .join(' · ');
    const number = series.parts > 1 ? ` (${series.part}/${series.parts})` : '';
    return name.slice(0, MAX_NAME - number.length) + number;
  };

  const choose = async (files: File[]) => {
    if (!files.length) return;
    const controller = new AbortController();
    const { signal } = controller;
    search.current = controller;
    setError(null);
    setStep({ name: 'searching', done: 0 });
    try {
      const onProgress = (done: number) => setStep({ name: 'searching', done });
      const found = await findSeries(files, onProgress, signal);
      if (!signal.aborted) setStep({ name: 'found', ...found });
    } catch (failure) {
      if (signal.aborted) return;
      setError(failure);
      setStep({ name: 'choose' });
    }
  };

  const series = step.name === 'found' ? step.series : [];
  const kept = series.filter(({ id }) => !left.has(id));
  const start = (event: FormEvent) => {
    event.preventDefault();
    const drafts = kept.flatMap((item): Draft[] => {
      const identity = identityOn(item);
      if (!identity) return [];
      return [
        {
          open: () => Promise.resolve(openSeries(item)),
          name: nameOf(item, identity),
          description: item.day
            ? t('documents.disc.day', { day: formatDay(item.day, { dateStyle: 'long' }) })
            : '',
          identity,
          hasText: false,
        },
      ];
    });
    if (drafts.length) setStep({ name: 'review', drafts });
  };
  const toggle = (id: string) => {
    const next = new Set(left);
    if (!next.delete(id)) next.add(id);
    setLeft(next);
  };

  return (
    <Dialog title={t('documents.disc.add')} onClose={onClose}>
      <form className="space-y-4" onSubmit={start}>
        {step.name === 'choose' && (
          <>
            <p className="text-sm">{t('documents.disc.intro')}</p>
            <label
              className={`${subtle} w-full cursor-pointer focus-within:outline-2 focus-within:outline-violet`}
            >
              <Disc3 aria-hidden className="size-5" />
              {t('documents.disc.choose')}
              <input
                type="file"
                multiple
                webkitdirectory=""
                className="sr-only"
                onChange={(event) => void choose([...(event.target.files ?? [])])}
              />
            </label>
            <p className="text-sm text-muted">{t('documents.disc.hint')}</p>
          </>
        )}
        {step.name === 'searching' && (
          <div className="space-y-3">
            <p role="status" className="text-sm text-muted">
              {t('documents.disc.searching', { percent: Math.round(step.done * 100) })}
            </p>
            <progress
              className="block h-2 w-full accent-violet"
              aria-label={t('documents.disc.add')}
              value={step.done}
            />
          </div>
        )}
        {step.name === 'found' && (
          <>
            {series.length > 0 ? (
              <fieldset>
                <legend className="text-sm font-bold">{t('documents.disc.series')}</legend>
                <p className="mt-1 text-sm text-muted">{t('documents.disc.keepIn')}</p>
                {series.map((item) => (
                  <label key={item.id} className="mt-3 flex items-center gap-3 text-sm">
                    <input
                      type="checkbox"
                      className="shrink-0 accent-violet"
                      checked={!left.has(item.id)}
                      onChange={() => toggle(item.id)}
                    />
                    <Preview series={item} />
                    <span className="min-w-0 break-words">
                      <span className="block font-bold">
                        {nameOf(
                          item,
                          identityOn(item) ?? { name: '', email: null, birthDate: null },
                        )}
                      </span>
                      <span className="text-muted">
                        {t('documents.images', { count: item.frames.length })}
                        {item.day && ` · ${formatDay(item.day, { dateStyle: 'medium' })}`}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            ) : (
              <p role="alert" className="text-sm font-bold">
                {t('documents.disc.none')}
              </p>
            )}
            {step.unreadable > 0 && (
              <p className="text-sm">
                {t('documents.disc.unreadable', { count: step.unreadable })}
              </p>
            )}
          </>
        )}
        <FormError error={error} />
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={subtle} onClick={onClose}>
            {t('common.cancel')}
          </button>
          {step.name === 'found' && series.length === 0 && (
            <button type="button" className={primary} onClick={() => setStep({ name: 'choose' })}>
              {t('common.retry')}
            </button>
          )}
          {series.length > 0 && (
            <button type="submit" className={primary} disabled={!kept.length || !session}>
              {t('documents.start')}
            </button>
          )}
        </div>
      </form>
    </Dialog>
  );
}
