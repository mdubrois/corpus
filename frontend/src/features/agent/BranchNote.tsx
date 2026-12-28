import { NotebookPen } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Entry, Turn } from '../../shared/api/types';
import { formatDate } from '../../shared/i18n/format';
import { FormError } from '../../shared/ui/States';
import { subtle, textAction } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import EntryDialog from '../entries/EntryDialog';
import { useShell } from '../layout/shellContext';
import EntryDetails from '../timeline/EntryDetails';
import { useNoteDraft } from './useInvestigations';

export type NoteEntry = Extract<Entry, { kind: 'note' }>;

/** The note made after a turn: what it is called, and when it was made. */
export function CreatedNote({ note }: { note: NoteEntry }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={textAction} onClick={() => setOpen(true)}>
        <NotebookPen size={16} aria-hidden="true" />
        <span className="break-words">{note.name}</span>
      </button>
      {note.created_at && (
        <p className="text-muted">
          {t('agent.noteCreated', {
            date: formatDate(note.created_at, { dateStyle: 'medium', timeStyle: 'short' }),
          })}
        </p>
      )}
      {open && <EntryDetails entry={note} onClose={() => setOpen(false)} />}
    </>
  );
}

/** At the end of a branch: sum it up as a note, or bring its note up to date. */
export function SummarizeBranch({
  id,
  turn,
  note,
  disabled,
}: {
  id: string;
  turn: Turn;
  /** The one the branch already has, made before its last turns. */
  note: NoteEntry | undefined;
  disabled: boolean;
}) {
  const { t } = useTranslation();
  const { notify } = useShell();
  const { data: session } = useSession();
  const draft = useNoteDraft(id);
  if (!session?.investigations_enabled || !session.consents.ai_analysis) return null;
  return (
    <>
      <button
        type="button"
        className={`${subtle} mt-2`}
        disabled={disabled || draft.isPending}
        onClick={() => draft.mutate(turn.id)}
      >
        <NotebookPen size={17} aria-hidden="true" />
        {t(draft.isPending ? 'agent.summarizing' : note ? 'agent.updateNote' : 'agent.summarize')}
      </button>
      <FormError error={draft.error} />
      {draft.data && (
        <EntryDialog
          entry={draft.data.note_id ? note : undefined}
          draft={draft.data}
          onClose={() => draft.reset()}
          onSaved={notify}
        />
      )}
    </>
  );
}
