import { ArrowLeft, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import { ApiError } from '../../shared/api/client';
import Dialog from '../../shared/ui/Dialog';
import { FormError, LoadError, Loading } from '../../shared/ui/States';
import { danger, panel, sectionTitle, subtle, textAction } from '../../shared/ui/styles';
import { useShell } from '../layout/shellContext';
import DiscussionGraph from './DiscussionGraph';
import { useAnswerState, useDeleteInvestigation, useInvestigation } from './useInvestigations';

/** One discussion, as a graph that reads from top to bottom. */
export default function DiscussionPage() {
  const { t } = useTranslation();
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const { notify } = useShell();
  const discussion = useInvestigation(id);
  const { running, error } = useAnswerState(id);
  const remove = useDeleteInvestigation();
  const [confirming, setConfirming] = useState(false);
  const { data } = discussion;
  const title = data && (data.name || t(`kind.${data.about}`));
  const gone = discussion.error instanceof ApiError && discussion.error.status === 404;

  return (
    <section className={`${panel} p-5 sm:p-6`} aria-label={title ?? t('agent.graph')}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link to="/agent" className={textAction}>
          <ArrowLeft size={16} aria-hidden="true" />
          {t('agent.allDiscussions')}
        </Link>
        {data && (
          <button
            type="button"
            className={`${subtle} size-11 px-0`}
            aria-label={t('agent.delete')}
            disabled={running}
            onClick={() => setConfirming(true)}
          >
            <Trash2 size={17} />
          </button>
        )}
      </div>
      {discussion.isPending && <Loading />}
      {gone && <p className="py-4 text-sm text-muted">{t('agent.discussionNotFound')}</p>}
      {discussion.isError && !gone && (
        <LoadError error={discussion.error} onRetry={() => void discussion.refetch()} />
      )}
      {data && (
        <>
          <h2 className={`mt-1 mb-4 break-words ${sectionTitle}`}>{title}</h2>
          {!running && <FormError error={error} />}
          <DiscussionGraph discussion={data} running={running} />
        </>
      )}
      {confirming && (
        <Dialog title={t('agent.confirmDelete')} onClose={() => setConfirming(false)}>
          <p className="mb-4 text-muted">{t('agent.confirmDeleteText')}</p>
          <FormError error={remove.error} />
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              className={danger}
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(id, {
                  onSuccess: () => {
                    notify(t('agent.deleted'));
                    void navigate('/agent');
                  },
                })
              }
            >
              {t('common.delete')}
            </button>
            <button type="button" className={subtle} onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
