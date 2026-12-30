import { CircleDot } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { TrackerStatus } from '../../shared/api/types';
import { formatDate } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { danger, primary, subtle } from '../../shared/ui/styles';
import { useShell } from '../layout/shellContext';
import {
  useAuthorizeOura,
  useDeleteOuraData,
  useDisconnectOura,
  useIsSyncingOura,
  useOuraStatus,
} from './useOura';

/** Settings of the Oura connector: the access, the last sync, and how to stop. */
export default function OuraCard({ consented }: { consented: boolean }) {
  const { t } = useTranslation();
  const status = useOuraStatus(consented);
  return (
    <article className="space-y-4 rounded-xl border border-line p-4">
      <div className="flex items-center gap-3">
        <CircleDot className="shrink-0 text-violet" size={21} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h4 className="font-bold">{t('oura.title')}</h4>
          <p className="text-sm text-muted">{t('oura.detail')}</p>
        </div>
      </div>
      {!consented && <p className="text-sm font-bold">{t('errors.consent_required')}</p>}
      {consented && status.isPending && <Loading />}
      {status.isError && <LoadError error={status.error} onRetry={() => void status.refetch()} />}
      {status.data && <Body status={status.data} />}
    </article>
  );
}

function Body({ status }: { status: TrackerStatus }) {
  const { t } = useTranslation();
  if (status.connected) return <Connected status={status} />;
  return (
    <>
      <p className="text-xs text-muted">{t('oura.priority')}</p>
      <div className="flex flex-wrap gap-2">
        <Authorize label="oura.connect" />
        <DeleteData />
      </div>
    </>
  );
}

function Connected({ status }: { status: TrackerStatus }) {
  const { t } = useTranslation();
  const { syncOura } = useShell();
  const syncing = useIsSyncingOura();
  const disconnect = useDisconnectOura();
  const last = status.last_synced_at;
  return (
    <>
      <div className="text-sm">
        <p className="font-bold">{t('oura.connected')}</p>
        <p role="status" className="text-muted">
          {syncing
            ? t('oura.syncing')
            : last
              ? t('sources.lastSync', {
                  date: formatDate(last, { dateStyle: 'medium', timeStyle: 'short' }),
                })
              : t('sources.neverSynced')}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={syncing} onClick={syncOura}>
          {t('sources.sync')}
        </button>
        <Authorize label="oura.reconnect" />
        <button
          type="button"
          className={subtle}
          disabled={disconnect.isPending}
          onClick={() => disconnect.mutate()}
        >
          {t('sources.disconnect')}
        </button>
        <DeleteData />
      </div>
      <FormError error={disconnect.error} />
      <p className="text-xs text-muted">{t('oura.priority')}</p>
      <p className="text-xs text-muted">{t('oura.disconnectHint')}</p>
    </>
  );
}

function Authorize({ label }: { label: 'oura.connect' | 'oura.reconnect' }) {
  const { t } = useTranslation();
  const authorize = useAuthorizeOura();
  return (
    <>
      <button
        type="button"
        className={label === 'oura.connect' ? primary : subtle}
        disabled={authorize.isPending || authorize.isSuccess}
        onClick={() => authorize.mutate()}
      >
        {t(label)}
      </button>
      <FormError error={authorize.error} />
    </>
  );
}

/** Also there once disconnected: the data stays then, and only one person can have some. */
function DeleteData() {
  const { t } = useTranslation();
  const remove = useDeleteOuraData();
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      <button type="button" className={subtle} onClick={() => setConfirming(true)}>
        {t('oura.deleteData')}
      </button>
      {confirming && (
        <Dialog title={t('oura.deleteConfirm')} onClose={() => setConfirming(false)}>
          <p className="text-sm">{t('oura.deleteText')}</p>
          <FormError error={remove.error} />
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button type="button" className={subtle} onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className={danger}
              disabled={remove.isPending}
              onClick={() => remove.mutate(undefined, { onSuccess: () => setConfirming(false) })}
            >
              {t('oura.deleteData')}
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}
