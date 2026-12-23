import { useMutation } from '@tanstack/react-query';
import { Sparkles } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { api } from '../../shared/api/endpoints';
import { defaultLanguage } from '../../shared/i18n';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { primary } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import ConsentCard from '../consent/ConsentCard';
import { useEntries, useRefreshTwin } from '../entries/useEntries';
import AgentCard from './AgentCard';
import AnalysisView from './AnalysisView';

export default function AgentPage() {
  const { t } = useTranslation();
  const { data: session } = useSession();
  const refresh = useRefreshTwin();
  const analyses = useEntries('analysis', 10);
  const entries = useEntries();
  const analyze = useMutation({
    mutationFn: () => api.analyze(session?.language ?? defaultLanguage),
    onSuccess: refresh,
  });
  const mode = session?.agent ?? 'disabled';

  return (
    <AgentCard>
      <div className="mt-4 space-y-4">
        {mode === 'disabled' && <p className="text-sm font-bold">{t('agent.disabled')}</p>}
        {mode === 'sample' && <p className="text-sm text-muted">{t('agent.sampleMode')}</p>}
        {mode !== 'disabled' &&
          (session?.consents.ai_analysis ? (
            <button
              type="button"
              className={primary}
              disabled={analyze.isPending}
              onClick={() => analyze.mutate()}
            >
              <Sparkles size={16} aria-hidden="true" />
              {t(analyze.isPending ? 'agent.running' : 'agent.run')}
            </button>
          ) : (
            <ConsentCard purpose="ai_analysis" granted={false} />
          ))}
        <FormError error={analyze.error} />
      </div>
      {analyses.isPending && <Loading />}
      {analyses.isError && (
        <LoadError error={analyses.error} onRetry={() => void analyses.refetch()} />
      )}
      {analyses.data?.items.map(
        (item) =>
          item.kind === 'analysis' && (
            <AnalysisView key={item.id} analysis={item} entries={entries.data?.items ?? []} />
          ),
      )}
      {analyses.data?.items.length === 0 && (
        <p className="mt-4 text-sm text-muted">{t('agent.empty')}</p>
      )}
    </AgentCard>
  );
}
