import { TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';

/** What must not wait, shown before anything else the agent says. */
export default function Urgent({ reason }: { reason: string }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="rounded-xl border-2 border-(--chart-heart) p-3">
      <p className="flex items-center gap-2 font-bold">
        <TriangleAlert size={17} aria-hidden="true" />
        {t('agent.urgent')}
      </p>
      <p className="mt-1">{reason}</p>
      <p className="mt-1 font-bold">{t('agent.urgentHelp')}</p>
    </div>
  );
}
