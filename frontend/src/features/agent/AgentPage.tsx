import { GitBranch, Plus, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { formatDate } from '../../shared/i18n/format';
import { LoadError, Loading } from '../../shared/ui/States';
import { eyebrow, panel, primary, sectionTitle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import AiKeyNotice from '../ai/AiKeyNotice';
import ConsentCard from '../consent/ConsentCard';
import NewDiscussion from './NewDiscussion';
import { useInvestigations } from './useInvestigations';

/** The discussions with the agent, and how to start one. */
export default function AgentPage() {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const discussions = useInvestigations();
  const [creating, setCreating] = useState(false);
  const consented = session?.consents.ai_analysis;
  const hasKey = session?.agent === 'claude';

  return (
    <section className={`${panel} glass-chrome p-5 sm:p-6`} aria-label={t('nav.agent')}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <p className={eyebrow}>{t('agent.eyebrow')}</p>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t('agent.intro')}</p>
        </div>
        {session?.investigations_enabled && consented && hasKey && (
          <button type="button" className={primary} onClick={() => setCreating(true)}>
            <Plus size={18} aria-hidden="true" />
            {t('agent.new')}
          </button>
        )}
      </div>
      {session && !session.investigations_enabled && (
        <p className="mt-4 text-sm font-bold">{t('agent.disabled')}</p>
      )}
      {session?.investigations_enabled && !consented && (
        <div className="mt-4">
          <ConsentCard purpose="ai_analysis" granted={false} />
        </div>
      )}
      {session?.investigations_enabled && !hasKey && <AiKeyNotice />}
      <h2 className={`mt-6 ${sectionTitle}`}>{t('agent.list')}</h2>
      {discussions.isPending && <Loading />}
      {discussions.isError && (
        <LoadError error={discussions.error} onRetry={() => void discussions.refetch()} />
      )}
      {discussions.data?.length === 0 && (
        <p className="py-4 text-sm text-muted">{t('agent.noDiscussion')}</p>
      )}
      <ul className="mt-3 space-y-3">
        {discussions.data?.map((item) => (
          <li key={item.id}>
            <Link
              to={`/agent/${item.id}`}
              className="glass-layer glass-button flex items-center gap-4 rounded-[20px] p-4 text-sm hover:text-violet"
            >
              <GitBranch size={20} aria-hidden="true" className="shrink-0 text-violet" />
              <span className="min-w-0 flex-1 break-words">
                <span className="font-bold">
                  {item.name || t(`kind.${item.about}`)}
                  <span className="font-normal text-muted"> · {t(`kind.${item.about}`)}</span>
                </span>
                <span className="mt-0.5 line-clamp-2 text-ink">{item.question}</span>
                <span className="mt-1 block text-xs text-muted">
                  {formatDate(item.updated_at, { dateStyle: 'long', timeStyle: 'short' })} ·{' '}
                  {t('agent.turns', { count: item.turn_count })}
                </span>
              </span>
              {item.urgent && (
                <TriangleAlert
                  size={18}
                  className="shrink-0 text-danger"
                  role="img"
                  aria-label={t('agent.urgent')}
                />
              )}
            </Link>
          </li>
        ))}
      </ul>
      {creating && <NewDiscussion onClose={() => setCreating(false)} />}
    </section>
  );
}
