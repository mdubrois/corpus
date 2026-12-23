import { useTranslation } from 'react-i18next';

import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';

/** Pop-up that says why the sync failed. The app goes on behind it. */
export default function SyncFailure({
  source,
  error,
  onRetry,
  onSettings,
  onClose,
}: {
  source: 'garmin' | 'calendar';
  error: Error;
  onRetry: () => void;
  onSettings: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const calendar = source === 'calendar';
  return (
    <Dialog title={t(calendar ? 'calendar.syncFailed' : 'sources.syncFailed')} onClose={onClose}>
      <FormError error={error} />
      <p className="mt-3 text-sm text-muted">
        {t(calendar ? 'calendar.syncFailedHint' : 'sources.syncFailedHint')}
      </p>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <button type="button" className={subtle} onClick={onSettings}>
          {t(calendar ? 'calendar.openSettings' : 'sources.openSettings')}
        </button>
        <button type="button" className={primary} onClick={onRetry}>
          {t('common.retry')}
        </button>
      </div>
    </Dialog>
  );
}
