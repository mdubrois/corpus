import { useTranslation } from 'react-i18next';

import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';

const texts = {
  garmin: ['sources.syncFailed', 'sources.syncFailedHint', 'sources.openSettings'],
  oura: ['oura.syncFailed', 'oura.syncFailedHint', 'oura.openSettings'],
  withings: ['withings.syncFailed', 'withings.syncFailedHint', 'withings.openSettings'],
  calendar: ['calendar.syncFailed', 'calendar.syncFailedHint', 'calendar.openSettings'],
} as const;

/** Pop-up that says why the sync failed. The app goes on behind it. */
export default function SyncFailure({
  source,
  error,
  onRetry,
  onSettings,
  onClose,
}: {
  source: keyof typeof texts;
  error: Error;
  onRetry: () => void;
  onSettings: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [title, hint, settings] = texts[source];
  return (
    <Dialog title={t(title)} onClose={onClose}>
      <FormError error={error} />
      <p className="mt-3 text-sm text-muted">{t(hint)}</p>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <button type="button" className={subtle} onClick={onSettings}>
          {t(settings)}
        </button>
        <button type="button" className={primary} onClick={onRetry}>
          {t('common.retry')}
        </button>
      </div>
    </Dialog>
  );
}
