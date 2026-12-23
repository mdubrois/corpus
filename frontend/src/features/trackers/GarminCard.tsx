import { Eye, EyeOff, Watch } from 'lucide-react';
import { useId, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { TrackerStatus } from '../../shared/api/types';
import { formatDate } from '../../shared/i18n/format';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { control, primary, subtle, textAction } from '../../shared/ui/styles';
import { useShell } from '../layout/shellContext';
import { useConnectGarmin, useDisconnectGarmin, useGarminStatus, useIsSyncing } from './useGarmin';

const KEY_PAGE = 'https://connect.garmin.com/app/settings/personalApiToken';

/** Settings of the Garmin connector: the key, the last sync, and how to stop. */
export default function GarminCard({ consented }: { consented: boolean }) {
  const { t } = useTranslation();
  const status = useGarminStatus(consented);
  return (
    <article className="space-y-4 rounded-xl border border-line p-4">
      <div className="flex items-center gap-3">
        <Watch className="shrink-0 text-violet" size={21} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h4 className="font-bold">{t('sources.garmin')}</h4>
          <p className="text-sm text-muted">{t('sources.garminDetail')}</p>
        </div>
      </div>
      {!consented && <p className="text-sm font-bold">{t('errors.consent_required')}</p>}
      {consented && status.isPending && <Loading />}
      {status.isError && <LoadError error={status.error} onRetry={() => void status.refetch()} />}
      {status.data && (status.data.connected ? <Connected status={status.data} /> : <KeyForm />)}
    </article>
  );
}

function Connected({ status }: { status: TrackerStatus }) {
  const { t } = useTranslation();
  const { syncGarmin } = useShell();
  const syncing = useIsSyncing();
  const disconnect = useDisconnectGarmin();
  const [replacing, setReplacing] = useState(false);
  const last = status.last_synced_at;
  return (
    <>
      <div className="text-sm">
        <p className="font-bold">{t('sources.keyInUse', { ending: status.key_ending })}</p>
        <p role="status" className="text-muted">
          {syncing
            ? t('sources.syncing')
            : last
              ? t('sources.lastSync', {
                  date: formatDate(last, { dateStyle: 'medium', timeStyle: 'short' }),
                })
              : t('sources.neverSynced')}
        </p>
      </div>
      {replacing ? (
        <KeyForm onDone={() => setReplacing(false)} />
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={primary} disabled={syncing} onClick={syncGarmin}>
            {t('sources.sync')}
          </button>
          <button type="button" className={subtle} onClick={() => setReplacing(true)}>
            {t('sources.replace')}
          </button>
          <button
            type="button"
            className={subtle}
            disabled={disconnect.isPending}
            onClick={() => disconnect.mutate()}
          >
            {t('sources.disconnect')}
          </button>
        </div>
      )}
      <FormError error={disconnect.error} />
      <p className="text-xs text-muted">{t('sources.disconnectHint')}</p>
    </>
  );
}

/** Once Garmin accepts the key, the first sync starts by itself. */
function KeyForm({ onDone }: { onDone?: () => void }) {
  const { t } = useTranslation();
  const { syncGarmin } = useShell();
  const connect = useConnectGarmin();
  const [key, setKey] = useState('');
  const [visible, setVisible] = useState(false);
  const fieldId = useId();
  const EyeIcon = visible ? EyeOff : Eye;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await connect.mutateAsync(key.trim());
    } catch {
      return; // shown below the field
    }
    syncGarmin();
    onDone?.();
  };
  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-3">
      <div>
        <label htmlFor={fieldId} className="block text-sm font-bold">
          {t('sources.key')}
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
            maxLength={512}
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
      <FormError error={connect.error} />
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={primary} disabled={connect.isPending}>
          {t(connect.isPending ? 'sources.connecting' : 'sources.connect')}
        </button>
        {onDone && (
          <button type="button" className={subtle} onClick={onDone}>
            {t('common.cancel')}
          </button>
        )}
        <a href={KEY_PAGE} target="_blank" rel="noreferrer" className={textAction}>
          {t('sources.keyHelp')}
        </a>
      </div>
    </form>
  );
}
