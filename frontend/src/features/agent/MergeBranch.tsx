import { GitMerge } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { Turn } from '../../shared/api/types';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import { branchStart, openEnds } from './progress';
import { useMerge } from './useInvestigations';
import { useTurnName } from './useTurnName';

/** Sets a branch aside, and tells the other branches chosen that it is not relevant. */
export default function MergeBranch({
  id,
  turns,
  start,
  disabled,
}: {
  id: string;
  turns: Turn[];
  /** First turn of the branch. */
  start: Turn;
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const nameOf = useTurnName(turns);
  const merge = useMerge(id);
  const [open, setOpen] = useState(false);
  const [left, setLeft] = useState<string[]>([]); // all the others are told
  const ends = openEnds(turns, start.id);
  const into = ends.filter((end) => !left.includes(end.id)).map((end) => end.id);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    merge.mutate({ turnId: start.id, into }, { onSuccess: () => setOpen(false) });
  };

  return (
    <>
      <button
        type="button"
        className={`${subtle} mt-2`}
        disabled={disabled}
        onClick={() => setOpen(true)}
      >
        <GitMerge size={15} aria-hidden="true" />
        {t('agent.merge')}
      </button>
      {open && (
        <Dialog title={t('agent.merge')} onClose={() => setOpen(false)}>
          <form onSubmit={submit} className="space-y-4 text-sm">
            <p className="font-bold break-words">{nameOf(start)}</p>
            <p className="text-muted">{t('agent.mergeText')}</p>
            <fieldset>
              <legend className="mb-1 font-bold">{t('agent.mergeInto')}</legend>
              {ends.map((end) => (
                <label key={end.id} className="flex min-h-11 items-center gap-3">
                  <input
                    type="checkbox"
                    className="size-5 shrink-0 accent-(--action)"
                    checked={!left.includes(end.id)}
                    onChange={({ target }) =>
                      setLeft(
                        target.checked
                          ? left.filter((other) => other !== end.id)
                          : [...left, end.id],
                      )
                    }
                  />
                  <span className="min-w-0 break-words">{nameOf(branchStart(turns, end))}</span>
                </label>
              ))}
            </fieldset>
            <FormError error={merge.error} />
            <button
              type="submit"
              className={primary}
              disabled={disabled || merge.isPending || into.length === 0}
            >
              {t('agent.mergeConfirm')}
            </button>
          </form>
        </Dialog>
      )}
    </>
  );
}
