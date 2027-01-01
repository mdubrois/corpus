import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import { clearUserData } from '../../shared/api/queryClient';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { danger, subtle } from '../../shared/ui/styles';
import EventList from '../activity/EventList';

/** What happened on the account, for the user to spot what they did not do. */
export default function ActivitySection() {
  const { t } = useTranslation();
  const [leaving, setLeaving] = useState(false);
  return (
    <>
      <p className="text-sm text-muted">{t('activity.text')}</p>
      <div className="space-y-2 rounded-xl border border-line p-4">
        <p className="text-sm">{t('activity.notYou')}</p>
        <button
          type="button"
          className={danger}
          aria-haspopup="dialog"
          onClick={() => setLeaving(true)}
        >
          {t('activity.signOutEverywhere')}
        </button>
      </div>
      <EventList
        queryKey={['security-events']}
        load={api.searchOwnEvents}
        loadAll={api.exportOwnEvents}
        label={t('activity.list')}
        more={t('activity.more')}
      />
      <p className="text-xs text-muted">{t('activity.hint')}</p>
      {leaving && <SignOutEverywhere onClose={() => setLeaving(false)} />}
    </>
  );
}

function SignOutEverywhere({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const signOut = useMutation({
    mutationFn: api.signOutEverywhere,
    onSuccess: () => clearUserData(client),
  });
  return (
    <Dialog title={t('activity.confirm')} onClose={onClose}>
      <p className="mb-4 text-muted">{t('activity.confirmText')}</p>
      <FormError error={signOut.error} />
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <button type="button" className={subtle} onClick={onClose}>
          {t('common.cancel')}
        </button>
        <button
          type="button"
          className={danger}
          disabled={signOut.isPending}
          onClick={() => signOut.mutate()}
        >
          {t('activity.signOutEverywhere')}
        </button>
      </div>
    </Dialog>
  );
}
