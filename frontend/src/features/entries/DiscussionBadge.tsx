import { MessagesSquare } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Entry } from '../../shared/api/types';
import { isFromDiscussion } from './entryForm';

/** Says that a note was made from a discussion, and opens it if it still exists. */
export default function DiscussionBadge({ entry }: { entry: Entry }) {
  const { t } = useTranslation();
  if (entry.kind !== 'note' || !isFromDiscussion(entry)) return null;
  const [id] = entry.investigation_ids;
  const content = (
    <>
      <MessagesSquare size={14} aria-hidden="true" />
      {t('agent.fromDiscussion')}
    </>
  );
  const style = 'flex w-fit items-center gap-1.5 text-sm text-violet';
  return id ? (
    // Above the area of a row that opens the details.
    <Link to={`/agent/${id}`} className={`${style} relative z-10 min-h-6 underline`}>
      {content}
    </Link>
  ) : (
    <p className={style}>{content}</p>
  );
}
