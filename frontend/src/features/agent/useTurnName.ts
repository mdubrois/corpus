import { useTranslation } from 'react-i18next';

import type { Turn } from '../../shared/api/types';

/** What a turn is about: its option, its question, or the branch that was set aside. */
export function useTurnName(turns: Turn[]): (turn: Turn) => string {
  const { t } = useTranslation();
  return (turn) => {
    const merged = turns.find(({ id }) => id === turn.merged_id);
    return merged
      ? t('agent.merged', { name: merged.option ?? merged.question })
      : (turn.option ?? turn.question);
  };
}
