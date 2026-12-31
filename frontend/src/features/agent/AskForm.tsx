import { Send } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { FormError } from '../../shared/ui/States';
import { control, primary } from '../../shared/ui/styles';
import { MAX_QUESTION } from './question';
import { useAsk } from './useInvestigations';

/** A question after a turn. */
export default function AskForm({
  id,
  turnId,
  disabled,
  onAsked,
}: {
  id: string;
  turnId: string;
  disabled: boolean;
  onAsked?: () => void;
}) {
  const { t } = useTranslation();
  const ask = useAsk(id);
  const [question, setQuestion] = useState('');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    ask.mutate({ turnId, question }, { onSuccess: onAsked });
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      <textarea
        className={`${control} py-2`}
        rows={2}
        required
        maxLength={MAX_QUESTION}
        aria-label={t('agent.question')}
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
      />
      <FormError error={ask.error} />
      <button
        type="submit"
        className={primary}
        disabled={disabled || ask.isPending || !question.trim()}
      >
        <Send size={15} aria-hidden="true" />
        {t('agent.ask')}
      </button>
    </form>
  );
}
