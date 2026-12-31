import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { Turn } from '../../shared/api/types';
import CopyButton from '../../shared/ui/CopyButton';
import { FormError } from '../../shared/ui/States';
import { optionText, sectionsOf, UNCERTAIN } from './optionSections';
import { SourceNames } from './Reasoning';
import { useExplore } from './useInvestigations';

type Option = Turn['options'][number];

/** The options of an answer. Each one chosen opens a branch. */
export default function OptionPicker({
  id,
  turn,
  opened,
  disabled,
  buttonClass,
}: {
  id: string;
  turn: Turn;
  /** Names of those that already have a branch. */
  opened: string[];
  disabled: boolean;
  buttonClass: string;
}) {
  const { t } = useTranslation();
  const explore = useExplore(id);
  const [chosen, setChosen] = useState<number[]>([]);
  const isOpened = (option: Option) => opened.includes(option.name);
  const waiting = chosen.filter((number) => !isOpened(turn.options[number]!));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    explore.mutate({ turnId: turn.id, options: waiting });
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <ul className="space-y-2">
        {turn.options.map((option, number) => (
          <li key={option.name} className="glass-layer rounded-2xl px-4 py-2">
            <div className="flex items-start justify-between gap-2">
              <label className="flex min-h-11 min-w-0 items-center gap-3">
                <input
                  type="checkbox"
                  className="size-5 shrink-0 accent-(--action)"
                  checked={isOpened(option) || chosen.includes(number)}
                  disabled={disabled || isOpened(option)}
                  onChange={({ target }) =>
                    setChosen(
                      target.checked
                        ? [...chosen, number].sort((a, b) => a - b)
                        : chosen.filter((other) => other !== number),
                    )
                  }
                />
                <span className="min-w-0 break-words">
                  <span className="font-bold">
                    {number + 1}. {option.name}
                  </span>
                  {isOpened(option) && <span className="text-muted"> · {t('agent.opened')}</span>}
                </span>
              </label>
              <CopyButton
                iconOnly
                label={t('agent.copyOption', { name: option.name })}
                text={optionText(option, t)}
                className="-me-4"
              />
            </div>
            <OptionDetails option={option} turn={turn} />
          </li>
        ))}
      </ul>
      <FormError error={explore.error} />
      {turn.options.some((option) => !isOpened(option)) && (
        <button
          type="submit"
          className={buttonClass}
          disabled={disabled || explore.isPending || waiting.length === 0}
        >
          {waiting.length
            ? t('agent.explore', { count: waiting.length })
            : t('agent.exploreChosen')}
        </button>
      )}
    </form>
  );
}

function OptionDetails({ option, turn }: { option: Option; turn: Turn }) {
  const { t } = useTranslation();
  const known = turn.steps.flatMap((step) => step.sources);
  // One entry can be read several times: it is named once.
  const evidence = option.evidence.flatMap((id) => known.find((source) => source.id === id) ?? []);
  return (
    <>
      <p className="break-words">{option.explanation}</p>
      <details className="mt-1">
        <summary className="min-h-8 cursor-pointer py-1 font-bold text-violet">
          {t('agent.details')}
        </summary>
        <div className="space-y-2 pb-2">
          {sectionsOf(option, t).map(({ emoji, name, items }) => (
            <div key={name}>
              <h4 className="font-bold">
                <span aria-hidden="true">{emoji} </span>
                {name}
              </h4>
              <ul className="list-disc space-y-1 ps-5">
                {items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ))}
          {option.uncertainty && (
            <p className="text-muted">
              <span aria-hidden="true">{UNCERTAIN} </span>
              {t('agent.uncertainty', { text: option.uncertainty })}
            </p>
          )}
          {evidence.length > 0 && <SourceNames sources={evidence} />}
        </div>
      </details>
    </>
  );
}
