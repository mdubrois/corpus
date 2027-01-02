import { useTranslation } from 'react-i18next';

import type { ConsentPurpose } from '../../shared/api/types';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import { useRecordConsent } from '../auth/useSession';

/** The aspects of each consent, in the order they are shown. */
const storageBlocks = [
  'entries',
  'documents',
  'garmin',
  'oura',
  'withings',
  'calendar',
  'protection',
  'control',
] as const;
const aiBlocks = [
  'identity',
  'analyses',
  'discussions',
  'web',
  'documents',
  'labels',
  'search',
  'calendar',
  'choice',
] as const;

/** One consent: its text, its state, and a button to give or withdraw it. */
export default function ConsentCard({
  purpose,
  granted,
}: {
  purpose: ConsentPurpose;
  granted: boolean;
}) {
  const { t } = useTranslation();
  const record = useRecordConsent();
  const storage = purpose === 'health_storage';
  const blocks = storage
    ? storageBlocks.map((block) => ({
        title: `consent.storage.title.${block}` as const,
        text: `consent.storage.text.${block}` as const,
      }))
    : aiBlocks.map((block) => ({
        title: `consent.ai.title.${block}` as const,
        text: `consent.ai.text.${block}` as const,
      }));
  return (
    <article className="glass-layer space-y-3 rounded-[20px] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-bold">{t(storage ? 'consent.storageTitle' : 'consent.aiTitle')}</h3>
        <span className="text-xs font-bold text-muted">
          {t(granted ? 'consent.granted' : 'consent.notGranted')}
        </span>
      </div>
      <div className="space-y-3">
        {blocks.map(({ title, text }) => (
          <section key={title}>
            <h4 className="text-sm font-bold">{t(title)}</h4>
            <p className="text-sm text-muted">{t(text)}</p>
          </section>
        ))}
      </div>
      <FormError error={record.error} />
      <button
        type="button"
        className={granted ? subtle : primary}
        disabled={record.isPending}
        onClick={() => record.mutate({ purpose, granted: !granted })}
      >
        {t(granted ? 'consent.withdraw' : 'consent.accept')}
      </button>
    </article>
  );
}
