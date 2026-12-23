import { CalendarDays } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { CalendarStatus, Session } from '../../shared/api/types';
import { formatDate } from '../../shared/i18n/format';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import { useShell } from '../layout/shellContext';
import {
  useAuthorizeCalendar,
  useCalendarStatus,
  useDisconnectCalendar,
  useIsImporting,
} from './useCalendar';

/** Settings of the Google Calendar connector. Titles go to an AI: without that consent,
 * the calendar can only be disconnected. */
export default function CalendarCard({ session }: { session: Session }) {
  const { t } = useTranslation();
  const stored = session.consents.health_storage;
  const status = useCalendarStatus(stored);
  const missing = !stored
    ? t('errors.consent_required')
    : session.agent === 'disabled'
      ? t('errors.agent_disabled')
      : !session.consents.ai_analysis && t('errors.ai_consent_required');
  return (
    <article className="space-y-4 rounded-xl border border-line p-4">
      <div className="flex items-center gap-3">
        <CalendarDays className="shrink-0 text-violet" size={21} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <h4 className="font-bold">{t('calendar.title')}</h4>
          <p className="text-sm text-muted">{t('calendar.detail')}</p>
        </div>
      </div>
      <p className="text-xs text-muted">{t('calendar.privacy')}</p>
      {missing && <p className="text-sm font-bold">{missing}</p>}
      {stored && status.isPending && <Loading />}
      {status.isError && <LoadError error={status.error} onRetry={() => void status.refetch()} />}
      {status.data?.connected && <Connected status={status.data} blocked={Boolean(missing)} />}
      {status.data?.connected === false && !missing && <Authorize label="calendar.connect" />}
    </article>
  );
}

function Connected({ status, blocked }: { status: CalendarStatus; blocked: boolean }) {
  const { t } = useTranslation();
  const { syncCalendar } = useShell();
  const syncing = useIsImporting();
  const disconnect = useDisconnectCalendar();
  const last = status.last_synced_at;
  return (
    <>
      <div className="text-sm">
        <p className="font-bold">{t('calendar.connected')}</p>
        <p role="status" className="text-muted">
          {syncing
            ? t('calendar.syncing')
            : last
              ? t('sources.lastSync', {
                  date: formatDate(last, { dateStyle: 'medium', timeStyle: 'short' }),
                })
              : t('sources.neverSynced')}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {!blocked && (
          <>
            <button type="button" className={primary} disabled={syncing} onClick={syncCalendar}>
              {t('sources.sync')}
            </button>
            <Authorize label="calendar.reconnect" />
          </>
        )}
        <button
          type="button"
          className={subtle}
          disabled={disconnect.isPending}
          onClick={() => disconnect.mutate()}
        >
          {t('sources.disconnect')}
        </button>
      </div>
      <FormError error={disconnect.error} />
      <p className="text-xs text-muted">{t('calendar.disconnectHint')}</p>
    </>
  );
}

function Authorize({ label }: { label: 'calendar.connect' | 'calendar.reconnect' }) {
  const { t } = useTranslation();
  const authorize = useAuthorizeCalendar();
  return (
    <>
      <button
        type="button"
        className={label === 'calendar.connect' ? primary : subtle}
        disabled={authorize.isPending || authorize.isSuccess}
        onClick={() => authorize.mutate()}
      >
        {t(label)}
      </button>
      <FormError error={authorize.error} />
    </>
  );
}
