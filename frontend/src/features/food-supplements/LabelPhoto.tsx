import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import type { SupplementLabel } from '../../shared/api/types';
import { FormError } from '../../shared/ui/States';
import { control } from '../../shared/ui/styles';
import AiKeyNotice from '../ai/AiKeyNotice';
import { useSession } from '../auth/useSession';
import ConsentCard from '../consent/ConsentCard';
import { cleanPhoto } from './cleanPhoto';

/** Takes a photo of the packaging and gives what the AI read on it. Nothing is saved. */
export default function LabelPhoto({ onRead }: { onRead: (label: SupplementLabel) => void }) {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const read = useMutation({
    mutationFn: async (file: File) => api.readSupplementLabel(await cleanPhoto(file)),
    onSuccess: onRead,
  });
  if (!session) return null;
  if (session.agent !== 'claude') return <AiKeyNotice />;
  if (!session.consents.ai_analysis) return <ConsentCard purpose="ai_analysis" granted={false} />;
  return (
    <div className="space-y-3">
      <label className="block text-sm font-bold">
        {t('foodSupplements.photo')}
        <input
          type="file"
          accept="image/jpeg,image/png"
          className={`mt-1 ${control} py-2`}
          disabled={read.isPending}
          aria-describedby="label-photo-notice"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = ''; // the same photo can be chosen again
            if (file) read.mutate(file);
          }}
        />
      </label>
      <p id="label-photo-notice" className="text-sm text-muted">
        {t('foodSupplements.photoNotice')}
      </p>
      {read.isPending && (
        <p role="status" className="text-sm text-muted">
          {t('foodSupplements.reading')}
        </p>
      )}
      <FormError error={read.error} />
    </div>
  );
}
