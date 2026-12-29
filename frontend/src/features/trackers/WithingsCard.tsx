import { HeartPulse } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { TrackerStatus } from '../../shared/api/types';
import { formatDate, formatNumber } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { danger, primary, subtle } from '../../shared/ui/styles';
import { useShell } from '../layout/shellContext';
import { toDisplayed, useUnits } from '../metrics/metricDisplay';
import {
  useAuthorizeWithings,
  useConfirmWithings,
  useDeleteWithingsData,
  useDisconnectWithings,
  useIsSyncingWithings,
  useWithingsStatus,
} from './useWithings';

/** Settings of the Withings connector. An account there can hold several people: nothing is
 * imported until the user says that the one who gave access is them. */
export default function WithingsCard({ consented }: { consented: boolean }) {
  const { t } = useTranslation();
  const status = useWithingsStatus(consented);
  return (
    <article className="space-y-4 rounded-xl border border-line p-4">
      <div className="flex items-center gap-3">
        <HeartPulse className="shrink-0 text-violet" size={21} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h4 className="font-bold">{t('withings.title')}</h4>
          <p className="text-sm text-muted">{t('withings.detail')}</p>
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
  if (status.needs_confirmation) return <Confirm status={status} />;
  if (status.connected) return <Connected status={status} />;
  return (
    <>
      <p className="text-xs text-muted">{t('withings.people')}</p>
      <p className="text-xs text-muted">{t('withings.priority')}</p>
      <div className="flex flex-wrap gap-2">
        <Authorize label="withings.connect" />
        <DeleteData />
      </div>
    </>
  );
}

function Confirm({ status }: { status: TrackerStatus }) {
  const { t } = useTranslation();
  const { syncWithings } = useShell();
  const { system, unitOf } = useUnits();
  const confirm = useConfirmWithings();
  const disconnect = useDisconnectWithings();
  const weighing = status.last_weighing;
  const busy = confirm.isPending || disconnect.isPending;
  return (
    <>
      <div className="text-sm">
        <p className="font-bold">{t('withings.isItYou')}</p>
        <p>
          {weighing
            ? t('withings.lastWeighing', {
                weight: `${formatNumber(toDisplayed('weight', weighing.weight_kg, system), 1)} ${unitOf('weight')}`,
                date: formatDate(weighing.date_time, { dateStyle: 'long' }),
              })
            : t('withings.noWeighing')}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={primary}
          disabled={busy}
          onClick={() => confirm.mutate(undefined, { onSuccess: () => syncWithings() })}
        >
          {t('withings.itIsMe')}
        </button>
        <button
          type="button"
          className={subtle}
          disabled={busy}
          onClick={() => disconnect.mutate()}
        >
          {t('withings.notMe')}
        </button>
      </div>
      <FormError error={confirm.error ?? disconnect.error} />
    </>
  );
}

function Connected({ status }: { status: TrackerStatus }) {
  const { t } = useTranslation();
  const { syncWithings } = useShell();
  const syncing = useIsSyncingWithings();
  const disconnect = useDisconnectWithings();
  const last = status.last_synced_at;
  return (
    <>
      <div className="text-sm">
        <p className="font-bold">{t('withings.connected')}</p>
        <p role="status" className="text-muted">
          {syncing
            ? t('withings.syncing')
            : last
              ? t('sources.lastSync', {
                  date: formatDate(last, { dateStyle: 'medium', timeStyle: 'short' }),
                })
              : t('sources.neverSynced')}
        </p>
      </div>
      {status.skipped > 0 && (
        <p className="text-sm">{t('withings.skipped', { count: status.skipped })}</p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={syncing} onClick={syncWithings}>
          {t('sources.sync')}
        </button>
        <Authorize label="withings.reconnect" />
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
      <p className="text-xs text-muted">{t('withings.priority')}</p>
      <p className="text-xs text-muted">{t('withings.disconnectHint')}</p>
    </>
  );
}

function Authorize({ label }: { label: 'withings.connect' | 'withings.reconnect' }) {
  const { t } = useTranslation();
  const authorize = useAuthorizeWithings();
  return (
    <>
      <button
        type="button"
        className={label === 'withings.connect' ? primary : subtle}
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
  const remove = useDeleteWithingsData();
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      <button type="button" className={subtle} onClick={() => setConfirming(true)}>
        {t('withings.deleteData')}
      </button>
      {confirming && (
        <Dialog title={t('withings.deleteConfirm')} onClose={() => setConfirming(false)}>
          <p className="text-sm">{t('withings.deleteText')}</p>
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
              {t('withings.deleteData')}
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}
