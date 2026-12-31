import { Plus } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { DocumentEntry, DocumentUpdate } from '../../shared/api/types';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import { merge, type Box } from './anonymize/boxes';
import { detect } from './anonymize/detect';
import type { Identity } from './anonymize/identity';
import type { Source } from './anonymize/source';
import BoxEditor from './BoxEditor';
import DocumentFields from './DocumentFields';
import Pager from './Pager';
import { uploadDocument } from './upload';

const NEW_BOX: Box = { x: 0.35, y: 0.45, width: 0.3, height: 0.1 };

type Step =
  { name: 'opening' } | { name: 'detecting' | 'saving'; done: number } | { name: 'review' };

/** A document to be. */
export interface Draft {
  open: () => Promise<Source>;
  /** First values of the form. */
  name: string;
  description?: string;
  /** What to look for and hide. */
  identity: Identity;
  /** Whether the AI may read it, to find it by its content. */
  hasText: boolean;
}

/** One document to be: finds what identifies the user, shows it, then saves the result.
 * The original stays in this component. */
export default function ReviewFile({
  draft,
  links,
  onSaved,
  onSkip,
}: {
  draft: Draft;
  links: Pick<DocumentUpdate, 'appointment_ids' | 'condition_ids'>;
  onSaved: (saved: DocumentEntry) => void;
  onSkip: () => void;
}) {
  const { t } = useTranslation();
  const [step, setStep] = useState<Step>({ name: 'opening' });
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [undetected, setUndetected] = useState(false);
  const [page, setPage] = useState(0);
  /** Boxes of each page; those of the first are for all of them if `same`. */
  const [boxes, setBoxes] = useState<Box[][]>([]);
  const [same, setSame] = useState(false);
  const [checked, setChecked] = useState(false);
  const [details, setDetails] = useState<DocumentUpdate>(() => ({
    name: draft.name,
    description: draft.description ?? '',
    ...links,
  }));
  const lifetime = useRef<AbortSignal>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    lifetime.current = signal;
    let opened: Source | undefined;
    const prepare = async () => {
      opened = await draft.open();
      if (signal.aborted) return opened.close();
      setSource(opened);
      setStep({ name: 'detecting', done: 0 });
      let found: Box[][] = [];
      try {
        const onProgress = (done: number) => signal.aborted || setStep({ name: 'detecting', done });
        found = await detect(opened, draft.identity, onProgress, signal);
      } catch {
        if (!signal.aborted) setUndetected(true); // the user can still draw the boxes
      }
      if (signal.aborted) return;
      const shared = opened.kind === 'sequence';
      setSame(shared);
      setBoxes(shared ? [merge(found.flat())] : found);
      setStep({ name: 'review' });
    };
    prepare().catch((failure: unknown) => signal.aborted || setError(failure));
    return () => {
      controller.abort();
      opened?.close();
    };
    // Read once: a session refreshed in the background must not start it all again.
  }, [draft]);

  const boxesOf = (index: number) => boxes[same ? 0 : index] ?? [];
  const change = (changed: Box[]) => {
    const next = Array.from({ length: source?.pageCount ?? 0 }, (_, index) => boxes[index] ?? []);
    next[same ? 0 : page] = changed;
    setBoxes(next);
  };
  const changeSame = (value: boolean) => {
    setBoxes(
      value
        ? [merge(boxes.flat())]
        : Array.from({ length: source?.pageCount ?? 0 }, () => boxes[0] ?? []),
    );
    setSame(value);
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const signal = lifetime.current;
    if (!source || !signal) return;
    const progress = (done: number) => signal.aborted || setStep({ name: 'saving', done });
    setError(null);
    progress(0);
    try {
      const anonymous = await source.anonymize(boxesOf, (done) => progress(done / 2));
      const { mimeType } = source;
      const saved = await uploadDocument(
        details,
        mimeType,
        anonymous,
        (done) => progress(0.5 + done / 2),
        signal,
        draft.hasText,
      );
      if (!signal.aborted) onSaved(saved);
    } catch (failure) {
      if (signal.aborted) return;
      setError(failure);
      setStep({ name: 'review' });
    }
  };

  const skip = (
    <button type="button" className={subtle} onClick={onSkip}>
      {t('documents.skip')}
    </button>
  );
  if (step.name !== 'review' || !source)
    return error ? (
      <FormError error={error}>{skip}</FormError>
    ) : (
      <div className="space-y-3 py-4">
        <p role="status" className="text-sm text-muted">
          {step.name === 'detecting' || step.name === 'saving'
            ? t(`documents.${step.name}`, { percent: Math.round(step.done * 100) })
            : t('documents.opening')}
        </p>
        <progress
          className="block h-2 w-full accent-violet"
          aria-label={t('documents.start')}
          value={'done' in step ? step.done : undefined}
        />
      </div>
    );

  const shown = boxesOf(page);
  return (
    <form
      className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]"
      onSubmit={(event) => void save(event)}
    >
      <div className="min-w-0 space-y-3">
        <p className="text-sm">{t('documents.review')}</p>
        {undetected && (
          <p
            role="alert"
            className="rounded-xl border border-(--chart-heart) px-4 py-3 text-sm font-bold"
          >
            {t('documents.detectionFailed')}
          </p>
        )}
        <div className="glass-surface sticky top-0 z-20 flex flex-wrap items-center gap-3 rounded-xl p-2">
          <Pager page={page} count={source.pageCount} onChange={setPage} />
          <button type="button" className={subtle} onClick={() => change([...shown, NEW_BOX])}>
            <Plus size={16} aria-hidden="true" />
            {t('documents.addBox')}
          </button>
          <span className="text-sm text-muted" aria-live="polite">
            {t('documents.boxes', { count: shown.length })}
          </span>
          {source.kind === 'sequence' && (
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="accent-violet"
                checked={same}
                onChange={(event) => changeSame(event.target.checked)}
              />
              {t('documents.same')}
            </label>
          )}
        </div>
        <BoxEditor source={source} page={page} boxes={shown} onChange={change} />
      </div>
      <div className="space-y-4">
        <DocumentFields value={details} onChange={setDetails} />
        <label className="flex min-h-11 items-center gap-3 text-sm font-bold">
          <input
            type="checkbox"
            className="shrink-0 accent-violet"
            checked={checked}
            onChange={(event) => setChecked(event.target.checked)}
            required
          />
          {t('documents.checked')}
        </label>
        <FormError error={error} />
        <div className="flex flex-wrap justify-end gap-2">
          {skip}
          <button type="submit" className={primary} disabled={!checked}>
            {t('common.save')}
          </button>
        </div>
      </div>
    </form>
  );
}
