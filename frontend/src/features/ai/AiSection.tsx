import { Eye, EyeOff } from 'lucide-react';
import { useId, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { AiSettings, AiUsage, Currency, Session } from '../../shared/api/types';
import { formatMoney, formatNumber, formatPercent } from '../../shared/i18n/format';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { control, primary, subtle, textAction } from '../../shared/ui/styles';
import { useAiSettings, useAiUsage, useDeleteAiKey, useSaveAiKey, useSaveAiLimit } from './useAi';

const KEY_PAGE = 'https://openrouter.ai/settings/keys';
const card = 'space-y-4 rounded-xl border border-line p-4';

/** Settings of the AI: the key of the user, what it costs, and the limit of the month. */
export default function AiSection({ session }: { session: Session }) {
  const settings = useAiSettings();
  if (settings.isPending) return <Loading />;
  if (settings.isError)
    return <LoadError error={settings.error} onRetry={() => void settings.refetch()} />;
  const { currency } = session;
  return (
    <>
      <KeyCard ending={settings.data.key_ending} />
      {settings.data.key_ending && <UsageCard currency={currency} />}
      {/* A new form in another currency: what was typed no longer means the same. */}
      <LimitCard key={currency} limit={settings.data.limit} currency={currency} />
    </>
  );
}

function KeyCard({ ending }: { ending: string | null }) {
  const { t } = useTranslation();
  const remove = useDeleteAiKey();
  const [replacing, setReplacing] = useState(false);
  return (
    <article className={card}>
      <div>
        <h4 className="font-bold">{t('ai.title')}</h4>
        <p className="text-sm text-muted">{t('ai.detail')}</p>
      </div>
      {ending && <p className="text-sm font-bold">{t('sources.keyInUse', { ending })}</p>}
      {!ending || replacing ? (
        <KeyForm onDone={ending ? () => setReplacing(false) : undefined} />
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={subtle} onClick={() => setReplacing(true)}>
              {t('sources.replace')}
            </button>
            <button
              type="button"
              className={subtle}
              disabled={remove.isPending}
              onClick={() => remove.mutate()}
            >
              {t('ai.deleteKey')}
            </button>
          </div>
          <FormError error={remove.error} />
          <p className="text-xs text-muted">{t('ai.deleteHint')}</p>
        </>
      )}
    </article>
  );
}

function KeyForm({ onDone }: { onDone?: () => void }) {
  const { t } = useTranslation();
  const save = useSaveAiKey();
  const [key, setKey] = useState('');
  const [visible, setVisible] = useState(false);
  const fieldId = useId();
  const EyeIcon = visible ? EyeOff : Eye;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(key.trim(), { onSuccess: onDone });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <div>
        <label htmlFor={fieldId} className="block text-sm font-bold">
          {t('ai.key')}
        </label>
        <div className="mt-1 flex items-center gap-2">
          <input
            id={fieldId}
            type={visible ? 'text' : 'password'}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            required
            minLength={20}
            maxLength={200}
            className={control}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <button
            type="button"
            className={`${subtle} size-11 shrink-0 px-0`}
            aria-label={t(visible ? 'sources.hideKey' : 'sources.showKey')}
            onClick={() => setVisible(!visible)}
          >
            <EyeIcon size={18} aria-hidden="true" />
          </button>
        </div>
      </div>
      <p className="text-xs text-muted">{t('sources.keyStored')}</p>
      <FormError error={save.error} />
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={primary} disabled={save.isPending}>
          {t(save.isPending ? 'sources.connecting' : 'common.save')}
        </button>
        {onDone && (
          <button type="button" className={subtle} onClick={onDone}>
            {t('common.cancel')}
          </button>
        )}
        <a href={KEY_PAGE} target="_blank" rel="noreferrer" className={textAction}>
          {t('ai.keyHelp')}
        </a>
      </div>
    </form>
  );
}

function UsageCard({ currency }: { currency: Currency }) {
  const { t } = useTranslation();
  const usage = useAiUsage(currency);
  return (
    <article className={card}>
      <h4 className="font-bold">{t('ai.usage')}</h4>
      {usage.isPending && <Loading />}
      {usage.isError && <LoadError error={usage.error} onRetry={() => void usage.refetch()} />}
      {usage.data && <Usage usage={usage.data} />}
      <p className="text-xs text-muted">{t('ai.usageHint')}</p>
    </article>
  );
}

function Usage({ usage }: { usage: AiUsage }) {
  const { t } = useTranslation();
  const { spent, limit, currency } = usage;
  const figures = [
    [t('ai.spent'), formatMoney(spent, currency)],
    [t('ai.input'), formatNumber(usage.input_tokens)],
    [t('ai.output'), formatNumber(usage.output_tokens)],
  ];
  const ratio = limit === null ? 0 : spent / limit;
  return (
    <>
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(140px,1fr))] gap-4">
        {figures.map(([name, value]) => (
          <div key={name}>
            <dt className="text-sm text-muted">{name}</dt>
            <dd className="font-display text-xl font-extrabold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {limit !== null && (
        <div className="space-y-2 text-sm">
          {/* The text below says the same. */}
          <div aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-lavender">
            <div
              className={`h-full rounded-full ${ratio >= 1 ? 'bg-danger' : 'bg-violet'}`}
              style={{ width: `${Math.min(ratio, 1) * 100}%` }}
            />
          </div>
          <p>
            {t('ai.ofLimit', {
              percent: formatPercent(ratio),
              limit: formatMoney(limit, currency),
            })}
          </p>
          {ratio >= 1 && <p className="font-bold text-danger">{t('ai.reached')}</p>}
        </div>
      )}
    </>
  );
}

function LimitCard({ limit, currency }: { limit: AiSettings['limit']; currency: Currency }) {
  const { t } = useTranslation();
  const save = useSaveAiLimit();
  const [draft, setDraft] = useState(limit?.currency === currency ? String(limit.amount) : '');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(Number(draft));
  };
  return (
    <article className={card}>
      <div>
        <h4 className="font-bold">{t('ai.limit')}</h4>
        <p role="status" className="text-sm text-muted">
          {limit
            ? t('ai.limitNow', { limit: formatMoney(limit.amount, limit.currency) })
            : t('ai.noLimit')}
        </p>
      </div>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm font-bold">
          {t('ai.limitField', { currency })}
          <input
            type="number"
            inputMode="decimal"
            required
            min="0.01"
            max="100000"
            step="0.01"
            className={`mt-1 ${control}`}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
          />
        </label>
        <p className="text-xs text-muted">{t('ai.limitHint')}</p>
        <FormError error={save.error} />
        <div className="flex flex-wrap gap-2">
          <button type="submit" className={primary} disabled={save.isPending}>
            {t('common.save')}
          </button>
          {limit && (
            <button
              type="button"
              className={subtle}
              disabled={save.isPending}
              onClick={() => save.mutate(null, { onSuccess: () => setDraft('') })}
            >
              {t('ai.removeLimit')}
            </button>
          )}
        </div>
      </form>
    </article>
  );
}
